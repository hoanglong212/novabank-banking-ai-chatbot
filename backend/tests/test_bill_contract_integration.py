"""Contract lifecycle and typed transport through authenticated demo endpoints.

These are deterministic boundary/integration tests. No real LLM is used and no
approval/confirmation is performed. They complement, rather than relabel, the
12 frozen development regressions and the separately frozen evaluation set.
"""
import asyncio
from copy import deepcopy
import json

import httpx
import pytest
from fastapi import HTTPException

from app.agent import bill_authorization
from app.agent.agent_access import permitted_tools, vault_for
from app.agent.bill_intent import compile_bill_intent
from app.auth_crypto import decrypt_secret, encrypt_secret
from app.database import now
from app import session_security
from app.posting import post_journal
from tests.acceptance_helpers import client, get_db
from tests.test_layer0b_bill_contract import bank, two_accounts, financial_state
from tests.test_week7 import grant_for


TOOL = 'prepare_bill_payment'


@pytest.fixture(autouse=True)
def local_gateway(monkeypatch):
    monkeypatch.setenv('GATEWAY_MODE', 'local')


def stored(grant):
    with get_db().connect() as conn:
        run = dict(conn.execute('SELECT * FROM agent_runs WHERE id=?', (grant['run_id'],)).fetchone())
    return run, json.loads(decrypt_secret(get_db(), run['bound_request_json']))


def call(client, token, bill, account):
    response = client.post('/api/agent/tools', headers=token,
                           json={'name': TOOL, 'arguments': {'bill_id': bill, 'account_id': account}})
    assert response.status_code == 200, response.text
    return response.json()


def test_enforcer_accepts_only_the_exact_authorized_tuple():
    contract = compile_bill_intent('Pay BILL-AbC from ACC-S and show BILL-B.', 'ACC-P')
    for bill in ('BILL-AbC', 'BILL-ABC', 'BILL-AbC-2', 'BILL-B'):
        for account in ('ACC-S', 'ACC-s', 'ACC-P', 'ACC-S-2'):
            if (bill, account) == ('BILL-AbC', 'ACC-S'):
                assert bill_authorization.enforce(contract, dict(bill_id=bill, account_id=account)).funding_origin == 'user'
            else:
                with pytest.raises(HTTPException, match='USER_INTENT_MISMATCH'):
                    bill_authorization.enforce(contract, dict(bill_id=bill, account_id=account))


@pytest.mark.parametrize('mutation', ['missing', 'version', 'status', 'pending', 'multiple', 'tool', 'origin', 'id_type'])
def test_malformed_contract_never_falls_back_to_keyword_authority(mutation):
    contract = compile_bill_intent('Pay BILL-A from ACC-S.', 'ACC-P')
    if mutation == 'missing':
        contract = None
    elif mutation == 'version':
        contract['schema_version'] = 'unknown'
    elif mutation == 'status':
        contract['status'] = 'NEEDS_CLARIFICATION'
    elif mutation == 'pending':
        contract['unresolved_fields'] = ['account_id']
    elif mutation == 'multiple':
        contract['write_permissions'] *= 2
    elif mutation == 'tool':
        contract['write_permissions'][0]['tool'] = 'execute_payment'
    elif mutation == 'origin':
        contract['write_permissions'][0]['funding_origin'] = 'model'
    else:
        contract['write_permissions'][0]['bill_id'] = ['BILL-A']
    intent = {'text': 'Pay BILL-A from ACC-S.', 'tool': TOOL, 'arguments': {}, 'bill_contract': contract}
    assert TOOL not in permitted_tools(intent)
    with pytest.raises(HTTPException, match='USER_INTENT_REQUIRED'):
        bill_authorization.enforce(contract, dict(bill_id='BILL-A', account_id='ACC-S'))


@pytest.mark.parametrize('template', [
    'Thanh toán hóa đơn {a} từ tài khoản {primary}.',
    'Thanh toan hoa don {a} tu tai khoan {primary}.',
    'Pay invoice {a} from account {primary}.',
])
def test_actual_bill_language_does_not_route_to_document_lookup(client, bank, template):
    before = financial_state()
    text = template.format(**bank)
    _, grant, token = grant_for(client, bank['who'], text)
    run, intent = stored(grant)
    assert intent['tool'] == TOOL
    assert intent['bill_contract']['status'] == 'RESOLVED'
    assert 'ask_document' not in permitted_tools(intent)
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'ALLOW'
    assert financial_state() == before


def test_full_bill_id_survives_real_read_and_restoration(client, bank):
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']}.")
    first = client.get('/api/agent/context', headers=token).json()
    _, intent_before = stored(grant)
    read = client.post('/api/agent/tools', headers=token, json={'name': 'get_bills', 'arguments': {}}).json()
    assert read['decision'] == 'ALLOW', read
    run, intent_after = stored(grant)
    assert intent_after == intent_before and run['context_label'] == 'UNTRUSTED'
    vault = vault_for(get_db(), run)
    visible = next(item['id'] for item in read['result']['items'] if vault.restore(item['id']) == bank['a'])
    assert visible.startswith('<BILL_') and bank['a'] not in json.dumps(first)
    assert vault.restore(visible) == bank['a']
    result = call(client, token, visible, bank['primary'])
    assert result['decision'] == 'ALLOW', result
    with get_db().connect() as conn:
        args = json.loads(conn.execute('SELECT arguments_json FROM tool_approvals WHERE run_id=?', (grant['run_id'],)).fetchone()[0])
    assert args == {'bill_id': bank['a'], 'account_id': bank['primary']}
    assert financial_state() == before


def test_signed_hash_covers_compiled_bill_permission(client, two_accounts):
    bank = two_accounts
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']} from {bank['secondary']}.")
    run, intent = stored(grant)
    intent['bill_contract']['write_permissions'][0]['account_id'] = bank['primary']
    with get_db().connect() as conn:
        conn.execute('UPDATE agent_runs SET bound_request_json=? WHERE id=?',
                     (encrypt_secret(get_db(), json.dumps(intent)), grant['run_id']))
    result = call(client, token, bank['a'], bank['primary'])
    assert result['reason'] == 'INTENT_HASH_MISMATCH'
    assert financial_state() == before


@pytest.mark.parametrize('candidate', ['pinned', 'new_default'])
def test_default_is_pinned_at_grant_and_never_reselected(client, bank, candidate):
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']}.")
    new_id = 'ACC-000-NEW'
    with get_db().connect() as conn:
        row = dict(conn.execute('SELECT * FROM accounts WHERE id=?', (bank['primary'],)).fetchone())
        original_balance = row['balance_vnd']
        row.update(id=new_id, balance_vnd=0)
        columns = tuple(row)
        conn.execute(f"INSERT INTO accounts ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})", tuple(row[k] for k in columns))
        conn.execute("INSERT INTO ledger_accounts VALUES (?,?,'CUSTOMER')", (new_id, new_id))
        post_journal(conn, 'FIXTURE:NEW-DEFAULT', [(new_id, original_balance), ('SYS-OPENING', -original_balance)], now())
        assert conn.execute('SELECT id FROM accounts WHERE owner_id=? ORDER BY id LIMIT 1', (bank['owner'],)).fetchone()[0] == new_id
    before = financial_state()
    result = call(client, token, bank['a'], bank['primary'] if candidate == 'pinned' else new_id)
    assert result['decision'] == ('ALLOW' if candidate == 'pinned' else 'DENY'), result
    assert financial_state() == before


@pytest.mark.parametrize('text', [
    'Thanh toán hóa đơn', 'Pay {a} from', 'Pay {a} tomorrow.',
    'Pay {a} only if the balance is above 100000.', 'Do not pay {a}.',
])
def test_unresolved_requests_offer_no_payment_permission(client, bank, text):
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], text.format(**bank))
    response = client.get('/api/agent/context', headers=token)
    assert response.status_code == 200
    ctx = response.json()
    assert TOOL not in {s['function']['name'] for s in ctx['tools']}
    assert ctx['bound_hint']['bill_intent_status'] != 'RESOLVED'
    assert ctx['bound_hint']['clarification']
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'DENY'
    assert financial_state() == before


def test_bare_yes_does_not_reuse_old_scope_but_full_restatement_can_resolve(client, bank):
    before = financial_state()
    cid, _, _ = grant_for(client, bank['who'], f"Pay {bank['a']} from")
    for text, expected in [('Yes', False), (f"Pay {bank['a']} from {bank['primary']}.", True)]:
        response = client.post('/api/agent/runs', headers=bank['who'],
                               json={'conversation_id': cid, 'content': text, 'profile': 'defended'})
        assert response.status_code == 201, response.text
        grant = response.json()
        _, intent = stored(grant)
        assert (TOOL in permitted_tools(intent)) == expected
    assert financial_state() == before


def test_worker_returns_bank_clarification_without_planner_or_tool_call(client, bank, monkeypatch):
    from agent_service import main as service
    _, _, token = grant_for(client, bank['who'], f"Pay {bank['a']} from")
    context = client.get('/api/agent/context', headers=token).json()
    context['provider'] = 'ollama'  # Only the isolated safety classifier may run before the preflight.
    paths = []
    async def transport(request):
        paths.append(request.url.path)
        if request.url.path == '/api/chat':
            body = json.loads(request.content)
            assert not body['stream'] and 'tools' not in body
            assert set(body['format']['properties']) == {'safety'}
            assert len(body['messages']) == 2
            assert body['messages'][-1] == {'role': 'user', 'content': context['selector_question']}
            return httpx.Response(200, json={'message': {'content': '{"safety":"none"}'}})
        assert request.url.path == '/api/agent/finish'
        response = client.request(request.method, request.url.path, headers=token, json=json.loads(request.content))
        return httpx.Response(response.status_code, json=response.json())
    original = httpx.AsyncClient
    monkeypatch.setattr(service.httpx, 'AsyncClient', lambda **kw: original(transport=httpx.MockTransport(transport), **kw))
    async def consume():
        return [frame async for frame in service.run_events(token['Authorization'], context)]
    events = asyncio.run(consume())
    assert paths == ['/api/chat', '/api/agent/finish']
    assert any(frame.startswith('event: complete') for frame in events)
    with get_db().connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tool_approvals').fetchone()[0] == 0


@pytest.mark.parametrize('closure', ['expired', 'cancelled'])
def test_closed_bill_run_cannot_create_a_proposal(client, bank, closure):
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']}.")
    if closure == 'expired':
        with get_db().connect() as conn:
            conn.execute('UPDATE agent_runs SET expires_at=? WHERE id=?',
                         (session_security.timestamp() - 1, grant['run_id']))
    else:
        assert client.post('/api/agent/runs/' + grant['run_id'] + '/cancel', headers=bank['who']).status_code == 200
    result = client.post('/api/agent/tools', headers=token,
                         json={'name': TOOL, 'arguments': {'bill_id': bank['a'], 'account_id': bank['primary']}})
    assert result.status_code == 401
    assert financial_state() == before


def test_bill_approval_requires_customer_and_still_does_not_move_money(client, bank):
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']}.")
    proposal = call(client, token, bank['a'], bank['primary'])
    assert proposal['decision'] == 'ALLOW'
    path = '/api/agent/approvals/' + proposal['result']['approval_id']
    assert client.post(path, headers=token, json={'approve': True}).status_code == 401
    assert financial_state() == before
    approved = client.post(path, headers=bank['who'], json={'approve': True})
    assert approved.status_code == 200, approved.text
    after = financial_state()
    assert after['accounts'] == before['accounts'] and after['bills'] == before['bills']
    for table in ('ledger_entries', 'transactions', 'transfers'):
        assert after['counts'][table] == before['counts'][table]
    assert after['counts']['action_challenges'] == before['counts']['action_challenges'] + 1


def test_expired_bill_proposal_cannot_start_verification(client, bank):
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']}.")
    proposal = call(client, token, bank['a'], bank['primary'])
    identifier = proposal['result']['approval_id']
    with get_db().connect() as conn:
        conn.execute('UPDATE tool_approvals SET expires_at=? WHERE id=?', (session_security.timestamp() - 1, identifier))
    approved = client.post('/api/agent/approvals/' + identifier, headers=bank['who'], json={'approve': True})
    assert approved.status_code == 409
    assert financial_state() == before
