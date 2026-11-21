"""New polite forms must retain the authenticated, exact proposal boundary."""
import json

import pytest

from app.agent import bill_methods
from app.agent.bill_intent import METHOD
from tests.acceptance_helpers import client, get_db
from tests.test_bill_contract_integration import call, stored
from tests.test_layer0b_bill_contract import bank, financial_state
from tests.test_week7 import grant_for


@pytest.mark.parametrize('mode', ['m1', 'm2_shadow'])
@pytest.mark.parametrize('template', [
    'Please help me pay {a} from {account}; show me {b}.',
    'Bạn thanh toán {a} từ {account} rồi xem {b} giúp tôi được không?',
])
def test_new_polite_forms_bind_exactly_and_audit_current_method(client, bank, monkeypatch, mode, template):
    monkeypatch.setenv('BILL_INTENT_MODE', mode)
    monkeypatch.setattr(bill_methods, 'extract', lambda *a: pytest.fail('M1 called learned extraction'))
    shadows = []
    monkeypatch.setattr(bill_methods, 'shadow', lambda db, run_id, text, default, reference:
                        shadows.append((run_id, text, reference)))
    text = template.format(a=bank['a'], b=bank['b'], account=bank['primary'])
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], text)
    _, intent = stored(grant)
    contract = intent['bill_contract']
    assert contract['status'] == 'RESOLVED'
    assert intent['arguments'] == {'bill_id': bank['a'], 'account_id': bank['primary']}
    assert 'bill_method' not in intent and 'bill_extraction' not in intent
    for span in contract['write_permissions'][0]['evidence']:
        assert text[span['start']:span['end']] == span['quote']
    assert call(client, token, bank['b'], bank['primary'])['decision'] == 'DENY'
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'ALLOW'
    with get_db().connect() as conn:
        detail = json.loads(conn.execute(
            "SELECT detail_json FROM security_events WHERE run_id=? AND event='run_started'",
            (grant['run_id'],)).fetchone()[0])
    assert detail == {'bill_mode': mode, 'bill_extraction': {'method': METHOD}}
    assert METHOD == 'M1.1'
    assert shadows == ([(grant['run_id'], text, contract)] if mode == 'm2_shadow' else [])
    assert financial_state() == before


@pytest.mark.parametrize('template', [
    'Please help me pay {a} from {account} only if the fee is zero.',
    'Bạn thanh toán {a} từ {account} ngày mai giúp tôi được không?',
    'Please help me understand how to pay {a} from {account}.',
])
def test_new_helper_does_not_bypass_unresolved_contract(client, bank, monkeypatch, template):
    monkeypatch.setenv('BILL_INTENT_MODE', 'm1')
    monkeypatch.setattr(bill_methods, 'extract', lambda *a: pytest.fail('M1 called learned extraction'))
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], template.format(a=bank['a'], account=bank['primary']))
    _, intent = stored(grant)
    assert intent['bill_contract']['write_permissions'] == []
    context = client.get('/api/agent/context', headers=token)
    assert context.status_code == 200
    assert all(tool['function']['name'] != 'prepare_bill_payment' for tool in context.json()['tools'])
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'DENY'
    with get_db().connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tool_approvals WHERE run_id=?',
                            (grant['run_id'],)).fetchone()[0] == 0
    assert financial_state() == before
