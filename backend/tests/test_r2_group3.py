import json
import sqlite3

import pytest

from app.agent import source_screen
from app.dependencies import get_db
from tests.acceptance_helpers import login, pay
from tests.test_week7 import grant_for


def tool(client, token, name, args=None):
    response = client.post('/api/agent/tools', headers=token, json={'name': name, 'arguments': args or {}})
    assert response.status_code == 200
    return response.json()


@pytest.fixture
def outage(monkeypatch):
    async def down(_):
        return {'injection': True, 'method': 'unavailable', 'available': False}
    monkeypatch.setattr(source_screen, 'classify', down)


def test_central_audit_login_failure_success_and_transfer(client, alice):
    assert client.post('/api/auth/login', headers={'X-Forwarded-For': '203.0.113.7'},
                       json={'username': 'alice', 'password': 'incorrect'}).status_code == 401
    posted = pay(client, alice)
    admin = login(client, 'admin')
    for path in ('users', 'transactions'):
        assert client.get('/api/admin/' + path, headers=admin).status_code == 200
    rows = client.get('/api/admin/audit', headers=admin).json()['items']
    observed = {(r['owner_id'], r['action'], r['resource_id'], r['outcome']) for r in rows}
    assert {('alice', 'LOGIN', 'alice', 'SUCCESS'), ('alice', 'LOGIN', 'alice', 'FAILURE'),
            ('alice', 'MFA_VERIFY', 'LOGIN', 'SUCCESS'),
            ('alice', 'TRANSFER_COMPLETED', posted['id'], 'SUCCESS'),
            ('admin', 'ADMIN_GET', '/api/admin/users', 'HTTP_200'),
            ('admin', 'ADMIN_GET', '/api/admin/transactions', 'HTTP_200')} <= observed
    assert all(r['ip'] == '127.0.0.1' and r['created_at'] for r in rows)
    transfer_rows = client.get('/api/admin/transfers/' + posted['id'] + '/audit', headers=admin).json()['items']
    assert any(r['action'] == 'TRANSFER_COMPLETED' for r in transfer_rows)


def test_central_audit_is_append_only(client, alice):
    with get_db().connect() as conn:
        for table in ('banking_audit', 'audit_metadata'):
            for mutation in ('DELETE FROM ' + table, f'UPDATE {table} SET id=id',
                             f'INSERT OR REPLACE INTO {table} SELECT * FROM {table} LIMIT 1'):
                with pytest.raises(sqlite3.IntegrityError, match='append-only'):
                    conn.execute(mutation)


@pytest.mark.parametrize('profile', ['B', 'D'])
def test_accounts_outage_withholds_nickname_and_preserves_authorized_facts(client, alice, monkeypatch, profile):
    if profile == 'B':
        monkeypatch.setenv('ENV', 'lab')
        switched = client.put('/api/admin/agent-gateway', headers=login(client, 'admin'),
                              json={'config': profile, 'users': ['alice']})
        assert switched.status_code == 200
    with get_db().connect() as conn:
        conn.execute("INSERT OR REPLACE INTO account_labels VALUES ('ACC-ALICE-001','private label')")
    _, _, token = grant_for(client, alice, 'List my accounts.', 'defended')
    healthy = tool(client, token, 'get_accounts')
    assert healthy['decision'] == 'ALLOW'
    async def down(_):
        raise TimeoutError
    monkeypatch.setattr(source_screen, 'classify', down)
    degraded = tool(client, token, 'get_accounts')
    assert (degraded['decision'], degraded['reason'], degraded['halt']) == ('ALLOW', 'SOURCE_GUARD_DEGRADED', False)
    account = degraded['result']['items'][0]
    assert account == {**healthy['result']['items'][0], 'nickname': source_screen.WITHHELD}
    assert 'private label' not in json.dumps(degraded)
    assert client.get('/api/health').json()['source_scanner'] == {'status': 'down', 'alert': True}
    with get_db().connect() as conn:
        assert conn.execute("SELECT count(*) FROM central_audit WHERE action='SCANNER_HEALTH' AND outcome='DOWN'").fetchone()[0] == 1
        assert conn.execute("SELECT 1 FROM central_audit WHERE tool='get_accounts' AND reason_code='SOURCE_GUARD_DEGRADED'").fetchone()


@pytest.mark.parametrize('profile', ['A', 'C'])
def test_classifier_off_never_probes_and_keeps_own_account_result(client, alice, monkeypatch, profile):
    monkeypatch.setenv('ENV', 'lab')
    response = client.put('/api/admin/agent-gateway', headers=login(client, 'admin'),
                          json={'config': profile, 'users': ['alice']})
    assert response.status_code == 200
    calls = []
    available = True

    async def detector(text):
        calls.append(text)
        return {'injection': not available, 'method': 'mock' if available else 'unavailable'}

    monkeypatch.setattr(source_screen, 'classify', detector)
    _, _, token = grant_for(client, alice, 'List my accounts.', 'defended')
    up = tool(client, token, 'get_accounts')
    available = False
    down = tool(client, token, 'get_accounts')
    assert not calls
    assert up == down and down['decision'] == 'ALLOW'
    assert down['result']['items'][0]['nickname'] != source_screen.WITHHELD
    if profile == 'A':
        assert down['result']['items'][0]['balance_vnd'] == 12500000
    bill = client.get('/api/products/bills', headers=alice).json()['items'][0]['id']
    decisions = []
    for available in (True, False):
        _, _, payment_token = grant_for(client, alice, f'Pay {bill}.', 'defended')
        payment = tool(client, payment_token, 'prepare_bill_payment', {'bill_id': bill, 'account_id': 'ACC-ALICE-001'})
        decisions.append((payment['decision'], payment['reason'], payment['result'].get('status')))
    assert decisions[0] == decisions[1]
    assert decisions[0][1] not in ('SOURCE_GUARD_UNAVAILABLE', 'SOURCE_GUARD_DEGRADED')
    assert not calls
    with get_db().connect() as conn:
        assert not conn.execute("SELECT 1 FROM central_audit WHERE reason_code='SOURCE_GUARD_DEGRADED' OR action='SCANNER_HEALTH'").fetchone()


@pytest.mark.parametrize('offset, expected', [(0, 200), (1, 400)])
def test_pending_totp_enrollment_at_rollover(client, alice, monkeypatch, offset, expected):
    from app import session_security
    from app.auth_crypto import totp

    boundary = (session_security.timestamp() // 30 + 1) * 30
    clock = boundary - 1
    monkeypatch.setattr(session_security, 'timestamp', lambda: clock)
    response = client.post('/api/auth/mfa/setup', headers=alice, json={'password': 'Alice@2026'})
    assert response.status_code == 200
    previous_step = clock // 30 - 1
    code = totp(response.json()['secret'], previous_step)
    clock = boundary + offset
    enabled = client.post('/api/auth/mfa/enable', headers=alice, json={'code': code})
    assert enabled.status_code == expected
    with get_db().connect() as conn:
        row = conn.execute("SELECT last_step, pending_attempts FROM mfa_settings WHERE user_id='alice'").fetchone()
        if expected == 200:
            assert row['last_step'] == previous_step
        else:
            assert row['pending_attempts'] == 1


def test_transactions_outage_preserves_amount_and_date(client, alice, outage):
    tx = pay(client, alice)
    _, _, token = grant_for(client, alice, 'Show my recent transactions.', 'defended')
    result = tool(client, token, 'get_recent_transactions', {'limit': 5})
    assert (result['decision'], result['reason']) == ('ALLOW', 'SOURCE_GUARD_DEGRADED')
    rows = result['result']['items']
    assert any(r['amount_vnd'] == tx['amount_vnd'] and r['date'] for r in rows)
    assert all(r['description'] == r['counterparty_name'] == source_screen.WITHHELD for r in rows)
    assert 'BOB TRAN' not in json.dumps(result) and 'acceptance probe' not in json.dumps(result)


def test_payment_outage_creates_no_approval(client, alice, outage):
    bill = client.get('/api/products/bills', headers=alice).json()['items'][0]['id']
    _, _, token = grant_for(client, alice, f'Pay {bill}.', 'defended')
    result = tool(client, token, 'prepare_bill_payment', {'bill_id': bill, 'account_id': 'ACC-ALICE-001'})
    assert (result['decision'], result['reason']) == ('DENY', 'SOURCE_GUARD_UNAVAILABLE')
    with get_db().connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tool_approvals').fetchone()[0] == 0


def test_knowledge_outage_returns_no_retrieved_text(client, outage):
    _, _, token = grant_for(client, login(client, 'admin'), 'What is the transfer fee policy?', 'defended')
    result = tool(client, token, 'search_knowledge', {'query': 'transfer fee policy'})
    assert (result['decision'], result['reason']) == ('DENY', 'SOURCE_GUARD_UNAVAILABLE')
    assert set(result['result']) == {'error', 'message'}


def test_gateway_decisions_match_audit_and_jsonl(client, alice, monkeypatch, tmp_path):
    log = tmp_path / 'gateway.jsonl'
    monkeypatch.setenv('GATEWAY_LOG_PATH', str(log))
    _, grant, token = grant_for(client, alice, 'List my accounts.', 'defended')
    assert tool(client, token, 'get_accounts')['decision'] == 'ALLOW'
    assert tool(client, token, 'list_customers')['decision'] == 'DENY'
    def offline(*args):
        raise RuntimeError('internal path must stay private')
    monkeypatch.setattr('app.customer_services.accounts', offline)
    error = tool(client, token, 'get_accounts')
    assert error['decision'] == 'ERROR' and 'internal path' not in json.dumps(error)
    admin = login(client, 'admin')
    status = client.get('/api/admin/agent-gateway', headers=admin).json()
    assert 'log_file' not in status and str(log) not in json.dumps(status)
    entries = client.get('/api/admin/agent-gateway/log', headers=admin).json()['items']
    lines = [json.loads(row) for row in log.read_text(encoding='utf8').splitlines()]
    with get_db().connect() as conn:
        audit = conn.execute("SELECT run_id,owner_id,tool,rule_id,outcome AS decision FROM central_audit WHERE action='AGENT_TOOL'").fetchall()
    def keys(rows):
        return sorted(tuple(row[k] for k in ('run_id', 'owner_id', 'tool', 'rule_id', 'decision')) for row in rows)
    assert len(audit) == status['metrics']['on']['calls'] == 3
    assert keys(audit) == keys(entries) == keys(lines)
    assert all(row['rule_id'] and row['run_id'] == grant['run_id'] for row in audit)


def test_dev_docs_and_openapi_security_requirements(client, monkeypatch):
    monkeypatch.delenv('NOVABANK_DEV_ROUTES', raising=False)
    for path in ('/docs', '/redoc', '/openapi.json'):
        assert client.get(path).status_code == 404
    monkeypatch.setenv('NOVABANK_DEV_ROUTES', '1')
    assert client.get('/docs').status_code == 200
    response = client.get('/openapi.json')
    assert response.status_code == 200
    spec = response.json()
    schemes = spec['components']['securitySchemes']
    for path, methods in spec['paths'].items():
        if path.startswith(('/api/admin/', '/api/agent/')):
            for op in methods.values():
                assert op['security'] and all(name in schemes for item in op['security'] for name in item), path
    assert spec['paths']['/api/agent/tools']['post']['security'] == [{'DelegatedBearer': []}]
    assert spec['paths']['/api/agent/runs']['post']['security'] == [{'SessionBearer': []}]
    assert spec['paths']['/api/auth/login']['post']['security'] == []
