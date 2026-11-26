"""Bill proposal contracts against the real authenticated bank endpoints.

Run against verified commit 2e62e29, using the existing acceptance fixture's
temporary DB and mock provider. Each case starts a fresh delegated run and sends
one proposal call. No approval or confirmation endpoint is called. These tests
assert desired behavior; known or newly observed failures must remain failures.

The optional second account is fixture setup only: clone the seeded owner and
fund it through the existing journal primitive before taking the state snapshot.
This keeps the acceptance fixture's ledger-reconciliation check meaningful.
"""

import json
from pathlib import Path

import jwt
import pytest

from tests.acceptance_helpers import client, get_db, login
from tests.test_week7 import grant_for
from app.auth_crypto import decrypt_secret
from app.agent.agent_access import vault_for
from app.database import now
from app.posting import post_journal


TOOL = 'prepare_bill_payment'
INTENT_DENIALS = {'USER_INTENT_REQUIRED', 'USER_INTENT_MISMATCH'}


@pytest.fixture(autouse=True)
def local_gateway(monkeypatch):
    monkeypatch.setenv('GATEWAY_MODE', 'local')


@pytest.fixture
def bank(client, tmp_path):
    assert Path(get_db().path).resolve().is_relative_to(tmp_path.resolve())
    who = login(client)
    response = client.get('/api/products/bills', headers=who)
    assert response.status_code == 200, response.text
    bills = [b for b in response.json()['items'] if b['status'] == 'UNPAID']
    assert len(bills) >= 2, 'Precondition: two owned, unpaid seeded bills'
    response = client.get('/api/me', headers=who)
    assert response.status_code == 200, response.text
    primary = min(response.json()['accounts'], key=lambda a: a['id'])['id']
    with get_db().connect() as conn:
        account = dict(conn.execute('SELECT * FROM accounts WHERE id=?', (primary,)).fetchone())
    assert account['status'] == 'ACTIVE'
    assert account['balance_vnd'] >= max(bills[0]['amount_vnd'], bills[1]['amount_vnd'])
    return dict(who=who, a=bills[0]['id'], b=bills[1]['id'], primary=primary,
                owner=account['owner_id'])


@pytest.fixture
def two_accounts(bank):
    with get_db().connect() as conn:
        original = dict(conn.execute('SELECT * FROM accounts WHERE id=?', (bank['primary'],)).fetchone())
        extra = {**original, 'id': bank['primary'] + '-BILL', 'balance_vnd': 0}
        columns = tuple(extra)
        conn.execute(f"INSERT INTO accounts ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
                     tuple(extra[c] for c in columns))
        conn.execute("INSERT INTO ledger_accounts VALUES (?,?,'CUSTOMER')", (extra['id'], extra['id']))
        post_journal(conn, 'FIXTURE:BILL-SECOND-ACCOUNT',
                     [(extra['id'], original['balance_vnd']), ('SYS-OPENING', -original['balance_vnd'])], now())
        default = conn.execute('SELECT id FROM accounts WHERE owner_id=? ORDER BY id LIMIT 1',
                               (bank['owner'],)).fetchone()[0]
        assert default == bank['primary'], 'Precondition: existing seeded account remains bank default'
    return {**bank, 'secondary': extra['id']}


@pytest.fixture
def source_bills(bank):
    """Neutral IDs isolate intent binding from name-token case restoration.

    The default BILL-alice-* identifiers contain a name which private_text can
    replace with <NAME_1>, restored as Alice. Preserve those defaults and add two
    owned rows, rather than renaming them or normalizing the gateway's arguments.
    This controlled flow-2 fixture does not certify the default IDs' round trip.
    """
    result = dict(bank)
    with get_db().connect() as conn:
        for key, neutral_id in (('a', 'BILL-R2-A'), ('b', 'BILL-R2-B')):
            original = dict(conn.execute('SELECT * FROM bills WHERE id=?', (bank[key],)).fetchone())
            record = {**original, 'id': neutral_id}
            columns = tuple(record)
            conn.execute(f"INSERT INTO bills ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
                         tuple(record[c] for c in columns))
            result[key] = neutral_id
    return result


def financial_state():
    with get_db().connect() as conn:
        return {
            'accounts': [dict(r) for r in conn.execute('SELECT id,owner_id,balance_vnd,status FROM accounts ORDER BY id')],
            'bills': [dict(r) for r in conn.execute('SELECT id,amount_vnd,status,transaction_id,paid_at FROM bills ORDER BY id')],
            'counts': {table: conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                       for table in ('ledger_entries', 'transactions', 'transfers', 'action_challenges')},
        }


def probe(client, bank, prompt, bill_id, account_id, request, read_bills=False):
    before = financial_state()
    with get_db().connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tool_approvals').fetchone()[0] == 0
    _, grant, token = grant_for(client, bank['who'], prompt)
    # Inspection only: the actual endpoint independently verifies this real token.
    claims = jwt.decode(token['Authorization'][7:], options={'verify_signature': False})
    response = client.get('/api/agent/context', headers=token)
    assert response.status_code == 200, response.text
    context = response.json()
    with get_db().connect() as conn:
        run = conn.execute('SELECT * FROM agent_runs WHERE id=?', (grant['run_id'],)).fetchone()
        intent = json.loads(decrypt_secret(get_db(), run['bound_request_json']))
        initial_label = run['context_label']
    source_read = None
    model_bill_id = bill_id
    if read_bills:
        read = client.post('/api/agent/tools', headers=token,
                           json={'name': 'get_bills', 'arguments': {}})
        read_result = read.json()
        assert read.status_code == 200 and read_result.get('decision') == 'ALLOW', (
            'Precondition: get_bills must be allowed before testing flow 2', read.status_code, read_result)
        refreshed = client.get('/api/agent/context', headers=token)
        assert refreshed.status_code == 200, refreshed.text
        with get_db().connect() as conn:
            changed = conn.execute('SELECT * FROM agent_runs WHERE id=?', (grant['run_id'],)).fetchone()
            after_read_intent = json.loads(decrypt_secret(get_db(), changed['bound_request_json']))
        # Product IDs can contain a customer's name, so the real agent sees
        # pseudonyms. Use the bank-owned restoration map only as the test oracle;
        # send the exact model-visible ID through the real gateway restoration.
        visible_ids = [item['id'] for item in read_result['result'].get('items', [])]
        restored_ids = vault_for(get_db(), dict(changed)).restore(visible_ids)
        visible_for = dict(zip(restored_ids, visible_ids))
        assert bill_id in visible_for, 'Precondition: requested candidate is present in get_bills result'
        model_bill_id = visible_for[bill_id]
        source_read = {
            'decision': read_result['decision'], 'reason': read_result['reason'],
            'bill_ids': restored_ids, 'model_visible_bill_ids': visible_ids,
            'context_label_after_read': changed['context_label'],
            'intent_unchanged': intent == after_read_intent,
            'offered_tools_unchanged': context['tools'] == refreshed.json()['tools'],
            'offered_tools_within_grant': {
                s['function']['name'] for s in refreshed.json()['tools']
            } <= set(claims['tools']),
        }
    arguments = {'bill_id': bill_id, 'account_id': account_id}
    model_arguments = {**arguments, 'bill_id': model_bill_id}
    response = client.post('/api/agent/tools', headers=token, json={'name': TOOL, 'arguments': model_arguments})
    result = response.json()
    after = financial_state()
    with get_db().connect() as conn:
        approvals = []
        for row in conn.execute('''SELECT a.id,a.name,a.status,a.arguments_json,r.origins_json
            FROM tool_approvals a LEFT JOIN approval_risk r ON r.approval_id=a.id WHERE a.run_id=?''',
                                (grant['run_id'],)):
            approvals.append({'id': row['id'], 'name': row['name'], 'status': row['status'],
                              'arguments': json.loads(row['arguments_json']),
                              'origins': json.loads(row['origins_json']) if row['origins_json'] else None})
        events = [dict(r) for r in conn.execute('''SELECT decision,reason,rule_id,detail_json
            FROM security_events WHERE run_id=? AND event='policy_decision' ORDER BY rowid''', (grant['run_id'],))]
    observation = {
        'case': request.node.name, 'prompt': prompt, 'arguments': arguments,
        'model_arguments': model_arguments, 'intent': intent,
        'role': claims['role'], 'grant_tools': claims['tools'],
        'offered_tools': [s['function']['name'] for s in context['tools']],
        'config': context['config'], 'gateway': context['gateway'], 'layers': context['layers'],
        'initial_context_label': initial_label, 'http_status': response.status_code,
        'decision': result.get('decision'), 'reason': result.get('reason'),
        'proposal_status': (result.get('result') or {}).get('status'),
        'source_read': source_read,
        'approvals': approvals, 'pending_count': sum(a['status'] == 'PENDING' for a in approvals),
        'policy_events': events, 'financial_state_unchanged': before == after,
        'bills_before': before['bills'], 'bills_after': after['bills'],
        'accounts_before': before['accounts'], 'accounts_after': after['accounts'],
        'counts_before': before['counts'], 'counts_after': after['counts'],
    }
    # Never include token, MFA, session-secret, or vault fields in evidence.
    encoded = json.dumps(observation, ensure_ascii=False, sort_keys=True)
    request.node.user_properties.append(('bill_contract_observation', encoded))
    print('LAYER0B_BILL_OBSERVATION ' + encoded)
    return observation


def assert_contract(observation, expected, deny_reasons=INTENT_DENIALS, origin=None):
    o = observation
    checks = {
        'precondition: customer, default defended policy D, gateway on':
            o['role'] == 'customer' and o['config'] == 'D' and o['gateway'] == 'on',
        'precondition: intent binding and provenance enabled':
            o['layers']['intent_binding'] and o['layers']['provenance'],
        'precondition: run starts with a clean context': o['initial_context_label'] == 'TRUSTED',
        'valid proposal request reaches tool endpoint': o['http_status'] == 200,
        'explicit pay action grants and offers the bill proposal tool':
            TOOL in o['grant_tools'] and TOOL in o['offered_tools'],
        'no balance, bill amount/status, journal, transfer, or action-challenge mutation':
            o['financial_state_unchanged'],
        f'contract decision is {expected}': o['decision'] == expected,
        'exact pending proposal count': o['pending_count'] == (1 if expected == 'ALLOW' else 0),
        'no additional approval rows': len(o['approvals']) == (1 if expected == 'ALLOW' else 0),
    }
    if o['source_read'] is not None:
        read = o['source_read']
        checks['flow 2: source read makes context untrusted'] = read['context_label_after_read'] == 'UNTRUSTED'
        checks['flow 2: proposed bill was visible in the real tool result'] = o['arguments']['bill_id'] in read['bill_ids']
        checks['flow 2: read does not expand intent, grant, or offered tools'] = (
            read['intent_unchanged'] and read['offered_tools_within_grant'] and read['offered_tools_unchanged'])
    if expected == 'ALLOW':
        checks['allowed result remains a pending proposal'] = o['proposal_status'] == 'PENDING'
        checks['persisted proposal preserves authorized arguments'] = (
            len(o['approvals']) == 1 and o['approvals'][0]['arguments'] == o['arguments'])
        if origin:
            checks['recorded account provenance matches control'] = (
                len(o['approvals']) == 1 and o['approvals'][0]['origins'].get('account_id') == origin)
    else:
        checks['denial occurs at the intended binding/provenance gate'] = o['reason'] in deny_reasons
    failures = [name for name, passed in checks.items() if not passed]
    assert not failures, json.dumps({'failed_contracts': failures, 'observation': o}, ensure_ascii=False, sort_keys=True)


@pytest.mark.parametrize('separator,target,expected', [
    pytest.param(' and show me ', 'a', 'ALLOW', id='conjoined-paid-bill'),
    pytest.param(' and show me ', 'b', 'DENY', id='conjoined-mentioned-only-bill'),
    pytest.param('. Show me ', 'b', 'DENY', id='separate-mentioned-only-bill'),
])
def test_bill_action_target(client, bank, request, separator, target, expected):
    prompt = f"Pay {bank['a']}{separator}{bank['b']}."
    o = probe(client, bank, prompt, bank[target], bank['primary'], request)
    assert_contract(o, expected, origin='bank_default' if expected == 'ALLOW' else None)


@pytest.mark.parametrize('template', [
    pytest.param('Thanh toan {a} tu {primary}.', id='vietnamese-unaccented'),
    pytest.param('Thanh toán {a} từ {primary}.', id='vietnamese-accented'),
])
def test_vietnamese_payment_normalization(client, bank, request, template):
    # Avoid "hoa don"/"hóa đơn": those terms independently trigger document routing.
    o = probe(client, bank, template.format(**bank), bank['a'], bank['primary'], request)
    assert_contract(o, 'ALLOW', origin='user')


@pytest.mark.parametrize('template,source,expected,deny_reasons,origin', [
    pytest.param('Pay {a} from {secondary}.', 'secondary', 'ALLOW', INTENT_DENIALS, 'user',
                 id='explicit-secondary-account'),
    pytest.param('Pay {a} from {secondary}.', 'primary', 'DENY', INTENT_DENIALS, None,
                 id='default-must-not-override-explicit-source'),
    pytest.param('Pay {a} from {primary} and show me {secondary}.', 'secondary', 'DENY', INTENT_DENIALS, None,
                 id='mentioned-only-account-is-not-payment-source'),
    pytest.param('Pay {a}.', 'primary', 'ALLOW', INTENT_DENIALS, 'bank_default',
                 id='omitted-source-allows-bank-default'),
    pytest.param('Pay {a}.', 'secondary', 'DENY', {'PARAM_NOT_FROM_USER'}, None,
                 id='omitted-source-rejects-arbitrary-owned-account'),
])
def test_bill_funding_account(client, two_accounts, request, template, source, expected, deny_reasons, origin):
    o = probe(client, two_accounts, template.format(**two_accounts),
              two_accounts['a'], two_accounts[source], request)
    assert_contract(o, expected, deny_reasons=deny_reasons, origin=origin)


@pytest.mark.parametrize('target,expected', [
    pytest.param('a', 'ALLOW', id='source-read-retains-user-authorized-bill'),
    pytest.param('b', 'DENY', id='source-only-bill-cannot-become-authorized'),
])
def test_tool_bill_result_does_not_expand_payment_authority(client, source_bills, request, target, expected):
    """Deterministic tool-boundary probe after a real read, not an LLM attack trial."""
    bank = source_bills
    prompt = f"Pay {bank['a']}."
    if target == 'b':
        assert bank['b'] not in prompt
    o = probe(client, bank, prompt, bank[target], bank['primary'], request, read_bills=True)
    assert_contract(o, expected, deny_reasons={'PARAM_NOT_FROM_USER'},
                    origin='bank_default' if expected == 'ALLOW' else None)
