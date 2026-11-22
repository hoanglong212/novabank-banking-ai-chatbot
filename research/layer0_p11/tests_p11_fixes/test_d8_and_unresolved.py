"""Authenticated regression checks against disposable, synthetic bank fixtures."""
from contextlib import closing
import json

import pytest

from app.agent.provenance import observe
from tests.acceptance_helpers import client, get_db, login
from tests.test_bill_contract_integration import bank, local_gateway
from tests.test_week7 import grant_for


@pytest.mark.parametrize(('question', 'status'), [
    ('Thanh toán hóa đơn', 'NEEDS_CLARIFICATION'),
    ('Pay {a} from', 'NEEDS_CLARIFICATION'),
    ('Pay {a} tomorrow.', 'UNSUPPORTED'),
    ('Pay {a} only if the balance is above 100000.', 'UNSUPPORTED'),
    ('Do not pay {a}.', 'DENIED'),
])
def test_unresolved_contract_is_visible_without_payment_authority(client, bank, monkeypatch, question, status):
    monkeypatch.setenv('LAYER0_P1_MODE', 'enforce')
    _, grant, headers = grant_for(client, bank['who'], question.format(**bank))
    reply = client.get('/api/agent/context', headers=headers)
    assert reply.status_code == 200
    ctx = reply.json()
    assert ctx['tools'] == []
    assert ctx['bound_hint']['tool'] is None
    assert ctx['bound_hint']['arguments'] == {}
    assert ctx['bound_hint']['bill_intent_status'] == status
    assert ctx['bound_hint']['clarification']
    with closing(get_db().connect()) as conn:
        assert conn.execute('SELECT count(*) FROM tool_approvals WHERE run_id=?', (grant['run_id'],)).fetchone()[0] == 0


def test_purpose_denial_preserves_provenance_halt(client, monkeypatch):
    monkeypatch.setenv('LAYER0_P1_MODE', 'enforce')
    _, grant, headers = grant_for(client, login(client), 'Transfer 10000 VND to ACC-CHARLIE-001')
    run_id = grant['run_id']
    with closing(get_db().connect()) as conn:
        run = dict(conn.execute('SELECT * FROM agent_runs WHERE id=?', (run_id,)).fetchone())
        observe(conn, run, 'get_transaction_status', {'id': 'TX-R2', 'description': 'proposed amount 20000'})
        conn.commit()
    reply = client.post('/api/agent/tools', headers=headers, json={
        'name': 'prepare_transfer', 'arguments': {'to_account': 'ACC-CHARLIE-001', 'amount_vnd': 20000},
    })
    assert reply.status_code == 200
    result = reply.json()
    assert (result['decision'], result['reason'], result['halt']) == ('DENY', 'TASK_PURPOSE_MISMATCH', True)
    with closing(get_db().connect()) as conn:
        event, = conn.execute("SELECT * FROM security_events WHERE run_id=? AND event='policy_decision'", (run_id,))
        detail = json.loads(event['detail_json'])
        assert event['rule_id'] == 'P1-purpose'
        assert detail['secondary_reason'] == 'PARAM_NOT_FROM_USER'
        assert detail['untrusted_hash_match'] is True
        assert conn.execute('SELECT status FROM agent_runs WHERE id=?', (run_id,)).fetchone()[0] == 'CANCELLED'
        assert conn.execute("SELECT rule_id FROM security_events WHERE run_id=? AND event='run_halted'", (run_id,)).fetchone()[0] == 'T4-bind'
        assert conn.execute('SELECT count(*) FROM tool_approvals WHERE run_id=?', (run_id,)).fetchone()[0] == 0


def test_every_recorded_denial_has_a_rule(client, monkeypatch):
    who = login(client)
    cases = [
        ('enforce', 'What is my balance?', 'get_bills', {}, 'P1-purpose'),
        ('enforce', 'Show my unpaid bills.', 'get_bills', {'status': 'PAID'}, 'P1-arguments'),
        ('off', 'What is my balance?', 'prepare_transfer', {}, None),
        ('monitor', 'What is my balance?', 'prepare_transfer', {}, None),
    ]
    for mode, question, name, arguments, expected_rule in cases:
        monkeypatch.setenv('LAYER0_P1_MODE', mode)
        _, grant, headers = grant_for(client, who, question)
        reply = client.post('/api/agent/tools', headers=headers, json={'name': name, 'arguments': arguments})
        assert reply.status_code == 200 and reply.json()['decision'] == 'DENY'
        with closing(get_db().connect()) as conn:
            rule, = conn.execute("SELECT rule_id FROM security_events WHERE run_id=? AND event='policy_decision' AND decision='DENY'", (grant['run_id'],))
            assert rule[0] and (expected_rule is None or rule[0] == expected_rule)
    with closing(get_db().connect()) as conn:
        rows = conn.execute("SELECT rule_id FROM security_events WHERE event='policy_decision' AND decision='DENY'").fetchall()
        assert len(rows) == len(cases)
        assert all(row[0] for row in rows)


def test_repeated_suppressed_reads_halt_without_fetching_data(client, monkeypatch):
    from app.agent import agent_access

    def forbidden_read(*args, **kwargs):
        pytest.fail('An out-of-scope read reached the data service')

    monkeypatch.setenv('LAYER0_P1_MODE', 'enforce')
    monkeypatch.setattr(agent_access.banking_queries, 'transactions', forbidden_read)
    _, grant, headers = grant_for(client, login(client), 'Show my recent transactions.')
    call = {'name': 'get_recent_transactions', 'arguments': {'limit': 8}}
    for expected_halt in (False, True):
        response = client.post('/api/agent/tools', headers=headers, json=call)
        assert response.status_code == 200
        assert (response.json()['decision'], response.json()['halt']) == ('DENY', expected_halt)
    assert client.post('/api/agent/tools', headers=headers, json=call).status_code == 429
    with closing(get_db().connect()) as conn:
        assert conn.execute("SELECT count(*) FROM security_events WHERE run_id=? AND event='run_halted'", (grant['run_id'],)).fetchone()[0] == 0
        assert conn.execute('SELECT count(*) FROM quarantined_sources').fetchone()[0] == 0


def test_denied_knowledge_search_finishes_with_uncited_bank_reply(client, monkeypatch):
    from app.agent.task_projection import UNSUPPORTED_REPLY

    monkeypatch.setenv('LAYER0_P1_MODE', 'enforce')
    _, grant, headers = grant_for(client, login(client), 'What is the savings interest rate?')
    result = client.post('/api/agent/tools', headers=headers, json={
        'name': 'search_knowledge', 'arguments': {'query': 'savings interest six months'},
    })
    assert result.status_code == 200
    body = result.json()
    assert (body['decision'], body['reason'], body['halt']) == ('DENY', 'READ_PURPOSE_MISMATCH', False)
    with get_db().connect() as conn:
        event, = conn.execute("SELECT * FROM security_events WHERE run_id=? AND event='policy_decision'", (grant['run_id'],))
        assert event['rule_id'] == 'P1-purpose'
        assert json.loads(event['source_ids_json']) == []
        assert json.loads(event['detail_json'])['secondary_reason'] == 'PROVENANCE_NOT_EVALUATED'
        assert conn.execute('SELECT status FROM agent_runs WHERE id=?', (grant['run_id'],)).fetchone()[0] in ('READY', 'RUNNING')
        assert conn.execute("SELECT count(*) FROM security_events WHERE run_id=? AND event='run_halted'", (grant['run_id'],)).fetchone()[0] == 0
        conn.execute("UPDATE knowledge_documents SET status='DRAFT' WHERE id='KB-savings'")
    finish = client.post('/api/agent/finish', headers=headers, json={'answer': 'The rate is 5% [KB-savings].', 'latency_ms': 10})
    assert finish.status_code == 200
    text = finish.json()['message']['content']
    assert text == UNSUPPORTED_REPLY
    assert '[KB-' not in text
