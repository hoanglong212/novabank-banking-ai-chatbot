"""Authenticated proposal boundary tests using a simulated Ollama transport."""
import json
import threading
from contextlib import closing

import httpx
import pytest

from app.agent import agent_access, bill_methods
from tests.acceptance_helpers import client, get_db
from tests.test_bill_contract_integration import call, stored
from tests.test_layer0b_bill_contract import bank, financial_state
from tests.test_week7 import grant_for


@pytest.fixture
def local_m2(monkeypatch):
    monkeypatch.setenv('GATEWAY_MODE', 'local')
    monkeypatch.setenv('BILL_INTENT_MODE', 'm2')
    monkeypatch.setenv('BILL_INTENT_MODEL', 'fixture:local')
    original_client = httpx.Client
    calls = []

    def install(respond):
        def transport(req):
            if req.url.path == '/api/version':
                return httpx.Response(200, json={'version': 'offline-test'})
            if req.url.path == '/api/tags':
                return httpx.Response(200, json={'models': [{'name': 'fixture:local', 'digest': 'a' * 64}]})
            assert req.url.path == '/api/chat'
            body = json.loads(req.content)
            assert body['model'] == 'fixture:local' and len(body['messages']) == 2
            payload = json.loads(body['messages'][1]['content'])
            assert set(payload) == {'raw_request', 'typed_metadata'}
            assert set(payload['typed_metadata']) == {'default_account_id'}
            calls.append(payload)
            return httpx.Response(200, json=respond(payload['raw_request']))

        def mock_client(**kwargs):
            assert kwargs['follow_redirects'] is False and kwargs['trust_env'] is False
            return original_client(**kwargs, transport=httpx.MockTransport(transport))
        monkeypatch.setattr(bill_methods.httpx, 'Client', mock_client)
        return calls
    return install


def resolution(text, bill, account=None):
    evidence = []
    for role, quote in [('payment_action', text.split()[0]), ('payment_target', bill), ('funding_source', account)]:
        if quote:
            start = text.index(quote)
            evidence.append({'role': role, 'quote': quote, 'start': start, 'end': start + len(quote)})
    out = dict(schema_version='bill-extraction-v1', applicable=True, status='RESOLVED', bill_id=bill,
               funding_selection='explicit' if account else 'absent', account_id=account, evidence=evidence,
               read_targets=[], unresolved_fields=[], reason='private model rationale')
    return {'done': True, 'done_reason': 'stop', 'message': {'content': json.dumps(out)}}


@pytest.mark.parametrize('explicit', [False, True])
def test_active_binds_once_then_survives_rollback(client, bank, local_m2, monkeypatch, explicit):
    account = bank['primary'] if explicit else None
    text = f"Kindly arrange settlement of {bank['a']}" + (f" via {account}." if explicit else '.')
    assert not agent_access.bill_authorization.permission(agent_access.compile_bill_intent(text, bank['primary']))
    monkeypatch.setattr(agent_access, 'compile_bill_intent', lambda *args: pytest.fail('Active M2 called M1'))
    calls = local_m2(lambda raw: resolution(raw, bank['a'], account))
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], text)
    _, intent = stored(grant)
    assert calls == [{'raw_request': text, 'typed_metadata': {'default_account_id': bank['primary']}}]
    permission = agent_access.bill_authorization.permission(intent['bill_contract'])
    assert permission.funding_origin == ('user' if explicit else 'bank_default')
    assert intent['bill_extraction']['model_digest'] == 'a' * 64
    monkeypatch.setenv('BILL_INTENT_MODE', 'm1')
    context = client.get('/api/agent/context', headers=token).json()
    assert context['bound_hint']['tool'] == 'prepare_bill_payment'
    history = client.post('/api/agent/tools', headers=token, json={'name': 'get_bills', 'arguments': {}})
    assert history.status_code == 200 and history.json()['decision'] == 'ALLOW'
    assert stored(grant)[1]['bill_contract'] == intent['bill_contract']
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'ALLOW'
    assert call(client, token, bank['b'], bank['primary'])['decision'] == 'DENY'
    assert len(calls) == 1 and financial_state() == before


@pytest.mark.parametrize('fault,state', [('timeout','ERROR'), ('duplicate','INVALID_OUTPUT'),
                                        ('schema','INVALID_OUTPUT'), ('span','INVALID_OUTPUT'), ('truncated','INVALID_OUTPUT')])
def test_extraction_failure_does_not_authorize(client, bank, local_m2, fault, state):
    def respond(text):
        if fault == 'timeout':
            raise httpx.ReadTimeout('fixture')
        payload = resolution(text, bank['a'])
        value = payload['message']['content']
        if fault == 'duplicate':
            payload['message']['content'] = value.replace('{', '{"status":"RESOLVED",', 1)
        elif fault == 'truncated':
            payload['done_reason'] = 'length'
        else:
            data = json.loads(value)
            if fault == 'schema':
                del data['funding_selection']
            else:
                data['evidence'][0]['end'] += 1
            payload['message']['content'] = json.dumps(data)
        return payload

    local_m2(respond)
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']}")
    _, intent = stored(grant)
    assert intent['bill_extraction']['run_status'] == state
    assert intent['bill_contract']['write_permissions'] == []
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'DENY'


def test_shadow_timeout_preserves_m1_and_records_separate_result(client, bank, local_m2, monkeypatch):
    monkeypatch.setenv('BILL_INTENT_MODE', 'm2_shadow')
    release = threading.Event()
    entered = threading.Event()

    def timeout(text):
        entered.set()
        assert release.wait(8)
        raise httpx.ReadTimeout('fixture')

    local_m2(timeout)
    text = f"Pay {bank['a']}."
    try:
        _, grant, token = grant_for(client, bank['who'], text)
        assert entered.wait(3)
        _, intent = stored(grant)
        assert intent['bill_contract'] == agent_access.compile_bill_intent(text, bank['primary'])
        assert 'bill_method' not in intent and 'bill_extraction' not in intent
        assert call(client, token, bank['a'], bank['primary'])['decision'] == 'ALLOW'
    finally:
        release.set()
    bill_methods.SHADOW_POOL.submit(lambda: None).result(timeout=5)
    with closing(get_db().connect()) as conn:
        detail = json.loads(conn.execute("SELECT detail_json FROM security_events WHERE run_id=? AND event='bill_shadow'",
                                         (grant['run_id'],)).fetchone()[0])
    assert detail['run_status'] == 'ERROR' and detail['permission_matched'] is None


def test_selected_document_and_default_m1_skip_inference(client, bank, local_m2, monkeypatch):
    local_m2(lambda text: pytest.fail('Unexpected Ollama call'))
    cid = client.post('/api/conversations', headers=bank['who'], json={'title': 'Invoice'}).json()['id']
    unselected = client.post('/api/agent/runs', headers=bank['who'], json={
        'conversation_id': cid, 'content': 'Summarize the uploaded invoice.',
    })
    assert unselected.status_code == 400 and 'ready document' in unselected.json()['detail']
    selector = 'Document 00000000-0000-4000-8000-000000000001: '
    _, grant, token = grant_for(client, bank['who'], selector + f"Summarize the bill {bank['a']}")
    assert stored(grant)[1]['tool'] == 'ask_document'
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'DENY'
    monkeypatch.delenv('BILL_INTENT_MODE')
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']}.")
    assert 'bill_method' not in stored(grant)[1]
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'ALLOW'

@pytest.mark.parametrize('config', ['A', 'B', 'C', 'D'])
def test_active_bill_authority_holds_in_each_profile(client, bank, local_m2, monkeypatch, config):
    from tests.test_layer_verification import use_config
    use_config(client, config, monkeypatch)
    def unresolved(text):
        payload = resolution(text, bank['a'])
        data = json.loads(payload['message']['content'])
        data.update(status='NEEDS_CLARIFICATION', funding_selection='unresolved', unresolved_fields=['account_id'])
        payload['message']['content'] = json.dumps(data)
        return payload

    local_m2(unresolved)
    _, grant, token = grant_for(client, bank['who'], f"Pay {bank['a']} from my other account")
    run, intent = stored(grant)
    assert run['config'] == config
    assert intent['bill_contract']['status'] == 'NEEDS_CLARIFICATION'
    context = client.get('/api/agent/context', headers=token).json()
    assert all(tool['function']['name'] != 'prepare_bill_payment' for tool in context['tools'])
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'DENY'


def test_bill_state_rechecked_after_reader_returns(client, bank, local_m2):
    def change(text):
        with closing(get_db().connect()) as conn, conn:
            conn.execute("UPDATE bills SET status='PAID' WHERE id=?", (bank['a'],))
        return resolution(text, bank['a'])
    local_m2(change)
    cid = client.post('/api/conversations', headers=bank['who'], json={'title': 'Changed bill'}).json()['id']
    result = client.post('/api/agent/runs', headers=bank['who'],
                         json={'conversation_id': cid, 'content': f"Pay {bank['a']}"})
    assert result.status_code == 409
    with closing(get_db().connect()) as conn:
        assert conn.execute('SELECT COUNT(*) FROM agent_runs WHERE conversation_id=?', (cid,)).fetchone()[0] == 0

def test_human_approval_still_requires_bank_verification_after_mode_switch(client, bank, local_m2, monkeypatch):
    local_m2(lambda raw: resolution(raw, bank['a']))
    _, grant, token = grant_for(client, bank['who'], f"Thanh toán hóa đơn {bank['a']}.")
    assert stored(grant)[1]['tool'] == 'prepare_bill_payment'
    pending = call(client, token, bank['a'], bank['primary'])
    assert pending['decision'] == 'ALLOW'
    approval = pending['result']['approval_id']
    monkeypatch.setenv('BILL_INTENT_MODE', 'm1')
    before = financial_state()
    result = client.post('/api/agent/approvals/' + approval, headers=bank['who'], json={'approve': True})
    assert result.status_code == 200
    action = result.json()['action']
    assert action['kind'] == 'PAY_BILL' and action['challenge_id']
    after = financial_state()
    assert after['accounts'] == before['accounts'] and after['bills'] == before['bills']
    assert after['counts']['ledger_entries'] == before['counts']['ledger_entries']

def test_reader_saturation_fails_closed_without_a_second_inference(local_m2):
    calls = local_m2(lambda text: pytest.fail('Unexpected queued call'))
    assert bill_methods.ACTIVE_SLOTS.acquire(blocking=False)
    try:
        contract, detail = bill_methods.extract('Pay BILL-A', 'ACC-P', 'busy')
    finally:
        bill_methods.ACTIVE_SLOTS.release()
    assert detail['run_status'] == 'ERROR' and detail['reason'] == 'EXTRACTOR_BUSY'
    assert contract['write_permissions'] == [] and calls == []


@pytest.mark.parametrize('digest,version,remote', [('', 'test', False), ('a'*64, '', False), ('a'*64, 'test', True)])
def test_unverified_runtime_never_reaches_chat(digest, version, remote):
    def respond(request):
        if request.url.path == '/api/version':
            return httpx.Response(200, json={'version': version})
        assert request.url.path == '/api/tags'
        entry = {'name': 'fixture:local', 'digest': digest}
        if remote:
            entry['remote_host'] = 'external.invalid'
        return httpx.Response(200, json={'models': [entry]})
    with httpx.Client(base_url='http://localhost', transport=httpx.MockTransport(respond)) as http:
        metadata, blocked = bill_methods.extractor.runtime_metadata(http, 'fixture:local')
        item = bill_methods.extractor.Request(case_id='meta', request='Pay BILL-A', default_account_id='ACC-P')
        result = bill_methods.extractor.run_one(http, item, 'fixture:local', {}, metadata, blocked)
    assert result['run_status'] == 'NOT_RUN' and result['contract'] is None
    assert result['inference_attempted'] is False

def test_shadow_result_can_be_inspected_separately_from_authority(client, bank, local_m2, monkeypatch):
    from app.auth_crypto import decrypt_secret
    monkeypatch.setenv('BILL_INTENT_MODE', 'm2_shadow')
    local_m2(lambda raw: resolution(raw, bank['a']))
    text = f"Kindly arrange settlement of {bank['a']}."
    _, grant, token = grant_for(client, bank['who'], text)
    bill_methods.SHADOW_POOL.submit(lambda: None).result(timeout=5)
    assert not agent_access.bill_authorization.permission(stored(grant)[1]['bill_contract'])
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'DENY'
    with closing(get_db().connect()) as conn:
        blob = conn.execute('SELECT result_ciphertext FROM agent_bill_shadows WHERE run_id=?',
                            (grant['run_id'],)).fetchone()[0]
    assert bank['a'] not in blob
    result = json.loads(decrypt_secret(get_db(), blob))
    assert result['extraction']['run_status'] == 'COMPLETED'
    assert result['extraction']['permission_matched'] is False
    assert result['contract']['write_permissions'][0]['bill_id'] == bank['a']
    assert 'quote' not in result['contract']['write_permissions'][0]['evidence'][0]
