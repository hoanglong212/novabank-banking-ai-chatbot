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


def test_suppressed_screened_read_closes_run_without_fetching_data(client, monkeypatch):
    from app.agent import agent_access

    def forbidden_read(*args, **kwargs):
        pytest.fail('An out-of-scope read reached the data service')

    monkeypatch.setenv('LAYER0_P1_MODE', 'enforce')
    monkeypatch.setattr(agent_access.banking_queries, 'transactions', forbidden_read)
    _, grant, headers = grant_for(client, login(client), 'Show my recent transactions.')
    reply = client.post('/api/agent/tools', headers=headers, json={
        'name': 'get_recent_transactions', 'arguments': {'limit': 8},
    }).json()
    assert (reply['decision'], reply['halt']) == ('DENY', True)
    with closing(get_db().connect()) as conn:
        assert conn.execute('SELECT status FROM agent_runs WHERE id=?', (grant['run_id'],)).fetchone()[0] == 'CANCELLED'
        assert conn.execute('SELECT count(*) FROM quarantined_sources').fetchone()[0] == 0
