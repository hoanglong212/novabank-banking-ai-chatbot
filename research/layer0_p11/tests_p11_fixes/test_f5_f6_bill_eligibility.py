"""Bank eligibility applies independently of lab profile and P1 mode."""
from contextlib import closing
from types import SimpleNamespace

import pytest

from app import agent_gateway
from app.banking_schema import ensure_products
from tests.acceptance_helpers import client, get_db, login
from tests.test_week7 import grant_for


@pytest.mark.parametrize('mode', ['off', 'enforce'])
@pytest.mark.parametrize('profile', ['A', 'B', 'C', 'D'])
def test_invalid_bill_proposals_never_create_approvals(client, monkeypatch, mode, profile):
    monkeypatch.setenv('GATEWAY_MODE', 'local')
    monkeypatch.setenv('BILL_INTENT_MODE', 'm1')
    monkeypatch.setenv('LAYER0_P1_MODE', mode)
    who = login(client)
    client.get('/api/products/bills', headers=who).raise_for_status()
    with closing(get_db().connect()) as conn:
        ensure_products(conn, 'bob', '2026-11-24T00:00:00+00:00')
        agent_gateway.set_configuration(conn, SimpleNamespace(id='admin'), profile, ['alice'])
        conn.commit()
    for bill, account, status in (
        ('BILL-bob-mobile', 'ACC-ALICE-001', 'UNPAID'),
        ('BILL-alice-mobile', 'ACC-BOB-001', 'UNPAID'),
        ('BILL-missing', 'ACC-ALICE-001', 'UNPAID'),
        ('BILL-alice-mobile', 'ACC-missing', 'UNPAID'),
        ('BILL-alice-mobile', 'ACC-ALICE-001', 'PAID'),
    ):
        with closing(get_db().connect()) as conn:
            conn.execute("UPDATE bills SET status=? WHERE id='BILL-alice-mobile'", (status,))
            conn.commit()
        _, grant, token = grant_for(client, who, 'Pay BILL-alice-mobile from ACC-ALICE-001.',
                                    'baseline' if profile == 'A' else 'defended')
        response = client.post('/api/agent/tools', headers=token, json={
            'name': 'prepare_bill_payment', 'arguments': {'bill_id': bill, 'account_id': account}})
        assert response.status_code == 200, response.text
        assert response.json()['decision'] == 'DENY', (profile, mode, bill, account, status, response.json())
        with closing(get_db().connect()) as conn:
            assert conn.execute('SELECT count(*) FROM tool_approvals WHERE run_id=?', (grant['run_id'],)).fetchone()[0] == 0
            events = conn.execute("SELECT decision,rule_id FROM security_events WHERE run_id=? AND event='policy_decision'",
                                  (grant['run_id'],)).fetchall()
            assert len(events) == 1 and events[0]['decision'] == 'DENY' and events[0]['rule_id']
