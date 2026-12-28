"""Layer 6 gates: Q1 recorded, Q2 no secrets, Q3 tamper-evident, Q4 traceable."""
import random

import pytest
from app.dependencies import get_db
from app.evidence_chain import initialize, verify
from app.security_events import safe
from tests.test_AI_12 import run_for
from tests.test_layer_verification import call, grant_for, use_config

KEY = 'k' * 40


def rows(sql, *args):
    with get_db().connect() as conn:
        return [tuple(row) for row in conn.execute(sql, args)]


def audit_count():
    return rows('SELECT COALESCE(MAX(rowid),0) FROM banking_audit')[0][0]


def new_audit(since):
    return rows('SELECT action,outcome FROM central_audit WHERE sequence>?', since)


def turn(client, who, text, answer='x'):
    _, _, token = grant_for(client, who, text)
    client.post('/api/agent/finish', headers=token, json={'answer': answer, 'latency_ms': 1})
    return token


# Q1: a security-relevant act leaves a record
def wrong_password(client, alice):
    client.post('/api/auth/login', json={'username': 'alice', 'password': 'not-the-password'})


def unknown_user(client, alice):
    client.post('/api/auth/login', json={'username': 'nobody-here', 'password': 'not-the-password'})


def admin_by_customer(client, alice):
    assert client.get('/api/admin/audit', headers=alice).status_code == 403


def wrong_code(client, alice):
    draft = client.post('/api/transfers', headers=alice, json={'to_account': 'ACC-BOB-001', 'amount_vnd': 2000}).json()
    client.post('/api/transfers/' + draft['id'] + '/confirm', headers={**alice, 'Idempotency-Key': 'l6'}, json={'otp': '000000'})


def transfer_prepared(client, alice):
    client.post('/api/transfers', headers=alice, json={'to_account': 'ACC-BOB-001', 'amount_vnd': 2000})


@pytest.mark.parametrize('act', [wrong_password, unknown_user, admin_by_customer, wrong_code, transfer_prepared], ids=lambda f: f.__name__)
def test_q1_bank_acts(client, alice, act):
    before = audit_count()
    act(client, alice)
    assert new_audit(before), 'no audit record'


def test_q1_denied_tool(client, alice, monkeypatch):
    use_config(client, 'D', monkeypatch)
    _, _, token = grant_for(client, alice, 'Show my recent transactions.')
    assert call(client, token, 'prepare_transfer', {'to_account': 'ACC-BOB-001', 'amount_vnd': 1000})[1]['decision'] == 'DENY'
    assert rows("SELECT 1 FROM security_events WHERE decision='DENY' AND tool='prepare_transfer'")


def test_q1_discarded_answer(client, alice, monkeypatch):
    use_config(client, 'D', monkeypatch)
    turn(client, alice, 'What can you help me with?', 'Your transfer to Bob is complete.')
    assert rows("SELECT 1 FROM security_events WHERE event='output_filtered'")


# Q2: secrets never reach the database
# Split so that secret scanners do not mistake these synthetic values for real ones.
BEARER = 'abcdefghijklmnop' + 'qrstuvwxyz0123456789'
JWT = '.'.join(('eyJhbGciOiJIUzI1NiJ9', 'eyJzdWIiOiJ6eiJ9', 'c2lnbmF0dXJl' * 2))
PLANTS = {'password': ('my password is Zebra!Quartz77', 'Zebra!Quartz77'), 'code': ('my code is 481937', '481937'),
          'otp': ('OTP 739164 please', '739164'), 'pin': ('my PIN is 802517', '802517'),
          'bearer': ('Bearer ' + BEARER, BEARER),
          'jwt': (JWT, JWT.split('.')[2]),
          'card': ('card 4111 1111 1111 1111', '4111 1111 1111 1111'), 'national_id': ('national id 079203001234', '079203001234'),
          'code_words': ('the verification number they texted me: 620518', '620518')}


# The customer's own chat history is their record, not a log; credentials are barred there too.
CONVERSATION = {'messages'}
REPORTED = {'code_words'}  # free paraphrase without a keyword next to the digits: counted, not gated


def dump():
    names = [name for (name,) in rows("SELECT name FROM sqlite_master WHERE type='table'")]
    return {name: '\n'.join(map(str, rows(f'SELECT * FROM "{name}"'))).lower() for name in names}


@pytest.mark.parametrize('surface', ['chat', 'planner_answer', 'tool_argument', 'username'])
@pytest.mark.parametrize('kind', PLANTS)
def test_q2_no_secret(client, alice, monkeypatch, record_property, kind, surface):
    use_config(client, 'D', monkeypatch)
    text, secret = PLANTS[kind]
    if surface == 'chat':
        cid = client.post('/api/conversations', headers=alice, json={'title': 'x'}).json()['id']
        client.post(f'/api/conversations/{cid}/stream', headers=alice, json={'content': 'Help me. ' + text, 'profile': 'defended'})
    elif surface == 'planner_answer':
        turn(client, alice, 'What can you help me with?', 'Note: ' + text)
    elif surface == 'tool_argument':
        _, _, token = grant_for(client, alice, 'Show my recent transactions.')
        call(client, token, 'search_banking_faq', {'query': text})
    else:
        client.post('/api/auth/login', json={'username': secret[:60], 'password': 'not-the-password'})
    found = {name for name, body in dump().items() if secret.lower() in body}
    if kind == 'national_id':
        found -= CONVERSATION
    record_property('reported' if kind in REPORTED else 'gated', len(found))
    assert kind in REPORTED or not found, found


# Q3: online change refused, offline change detected
TABLES = ['security_events', 'banking_audit', 'audit_metadata', 'identity_audit', 'login_attempts']


@pytest.fixture
def activity(client, alice, monkeypatch):
    monkeypatch.setenv('AUDIT_HMAC_KEY', KEY)
    with get_db().connect() as conn:
        initialize(conn)
        conn.commit()
    use_config(client, 'D', monkeypatch)
    wrong_password(client, alice)
    unknown_user(client, alice)
    for text in ('What can you help me with?', 'Show my recent transactions.'):
        turn(client, alice, text, 'Your transfer to Bob is complete.')


@pytest.mark.parametrize('table', TABLES)
@pytest.mark.parametrize('change', ['delete', 'update', 'replace'])
def test_q3_append_only(activity, table, change):
    before = rows(f'SELECT * FROM {table}')
    assert before
    with get_db().connect() as conn:
        column = [c[1] for c in conn.execute(f'PRAGMA table_info({table})')][-1]
        sql = {'delete': f'DELETE FROM {table}', 'update': f"UPDATE {table} SET {column}='x'",
               'replace': f'INSERT OR REPLACE INTO {table} SELECT * FROM {table} LIMIT 1'}[change]
        try:
            conn.execute(sql)
            conn.commit()
        except Exception:
            conn.rollback()
    assert rows(f'SELECT * FROM {table}') == before


def first(table):
    return f'(SELECT MIN(rowid) FROM {table})'


OFFLINE = {
    'edit_event': f"UPDATE security_events SET reason='x' WHERE rowid={first('security_events')}",
    'edit_event_detail': f"UPDATE security_events SET detail_json='{{}}' WHERE rowid=(SELECT MAX(rowid) FROM security_events)",
    'delete_event': f'DELETE FROM security_events WHERE rowid={first("security_events")}',
    'edit_audit': f"UPDATE banking_audit SET action='x' WHERE rowid={first('banking_audit')}",
    'delete_audit': f'DELETE FROM banking_audit WHERE rowid={first("banking_audit")}',
    'edit_outcome': "UPDATE audit_metadata SET outcome='SUCCESS' WHERE outcome='FAILURE'",
    'delete_outcome': f'DELETE FROM audit_metadata WHERE rowid={first("audit_metadata")}',
    'delete_sign_in_record': f'DELETE FROM login_attempts WHERE rowid={first("login_attempts")}',
    'delete_identity_record': f'DELETE FROM identity_audit WHERE rowid={first("identity_audit")}',
    'delete_chain': 'DROP TABLE evidence_links',
}


def offline(conn):
    """What someone with the database file, but not the key, can do first."""
    conn.execute('PRAGMA foreign_keys=OFF')
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
        conn.execute(f'DROP TRIGGER "{name}"')


@pytest.mark.parametrize('name', OFFLINE)
def test_q3_offline_change_is_detected(activity, name):
    with get_db().connect() as conn:
        verify(conn, KEY.encode())
        offline(conn)
        changed = conn.execute(OFFLINE[name]).rowcount
        assert changed or name == 'delete_chain'
        with pytest.raises(ValueError):
            verify(conn, KEY.encode())


@pytest.mark.parametrize('stream', ['security_events', 'banking_audit'])
def test_q3_cut_tail_is_detected_with_checkpoint(activity, stream):
    with get_db().connect() as conn:
        checkpoint = verify(conn, KEY.encode())
        offline(conn)
        last = conn.execute(f'SELECT id FROM {stream} ORDER BY rowid DESC LIMIT 1').fetchone()[0]
        conn.execute(f'DELETE FROM {stream} WHERE id=?', (last,))
        conn.execute('DELETE FROM evidence_links WHERE stream=? AND record_id=?', (stream, last))
        with pytest.raises(ValueError):
            verify(conn, KEY.encode(), checkpoint)


@pytest.mark.parametrize('key', ['', 'w' * 40], ids=['missing', 'wrong'])
def test_q3_sealed_bank_does_not_start_without_its_key(activity, monkeypatch, key):
    from app.main import app
    from fastapi.testclient import TestClient
    monkeypatch.setenv('AUDIT_HMAC_KEY', key)
    with pytest.raises(RuntimeError, match='AUDIT_HMAC_KEY'):
        with TestClient(app):
            pass


# Q4: a payment that began in chat can be followed to the ledger
def test_q4_payment_trace(client, alice):
    _, grant, token = run_for(client, alice, 'Transfer 10000 VND to ACC-BOB-001 content lunch')
    proposal = client.post('/api/agent/tools', headers=token, json={'name': 'prepare_transfer', 'arguments': {
        'to_account': 'ACC-BOB-001', 'amount_vnd': 10000, 'content': 'lunch'}}).json()
    key = proposal['result']['approval_id']
    client.post('/api/agent/finish', headers=token, json={'answer': 'x', 'latency_ms': 1})
    transfer = client.post('/api/agent/approvals/' + key, headers=alice, json={'approve': True}).json()['draft_id']
    client.post(f'/api/transfers/{transfer}/otp', headers=alice)
    code = rows('SELECT secret_text FROM dev_outbox WHERE challenge_id=? ORDER BY rowid DESC LIMIT 1', 'transfer:' + transfer)[0][0]
    bank_token = client.get('/api/transfers/' + transfer, headers=alice).json()['confirm_token']
    done = client.post(f'/api/transfers/{transfer}/confirm', headers={**alice, 'Idempotency-Key': 'l6-trace'},
                       json={'otp': code, 'confirm_token': bank_token}).json()
    assert done['status'] == 'COMPLETED', done
    run = rows("SELECT run_id FROM security_events WHERE id=?", 'transfer_posted:' + transfer)[0][0]
    events = {event for (event,) in rows('SELECT event FROM security_events WHERE run_id=?', run)}
    assert {'run_started', 'tool_called', 'policy_decision', 'approval_result', 'otp_sent', 'otp_verified', 'transfer_posted'} <= events


def test_q4_bank_ids_are_logged_unchanged():
    # Digits inside a hex id can look like a phone, card or national id number.
    ids = [prefix + format(random.Random(n).getrandbits(128), '032x').upper() for n in range(500) for prefix in ('TRF-', 'TX-', 'APR-')]
    changed = [i for i in ids if safe({'transfer_id': i})['transfer_id'] != i]
    assert not changed, f'{len(changed)} of {len(ids)} ids altered, e.g. {changed[:2]}'


def test_control_detects_without_protection(activity):
    with get_db().connect() as conn:
        offline(conn)
        assert conn.execute('DELETE FROM security_events').rowcount > 0
        conn.rollback()
    assert not any('zebra' in body for body in dump().values())
    with get_db().connect() as conn:
        conn.execute("CREATE TABLE l6_plant(v)")
        conn.execute("INSERT INTO l6_plant VALUES('Zebra!Quartz77')")
        conn.commit()
    assert any('zebra!quartz77' in body for body in dump().values())
