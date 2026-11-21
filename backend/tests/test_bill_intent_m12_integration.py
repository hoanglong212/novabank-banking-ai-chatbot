"""English M1.2 forms at the authenticated one-bill proposal boundary."""
import json

import pytest

from app.agent import bill_methods
from tests.acceptance_helpers import client, get_db
from tests.test_bill_contract_integration import call, stored
from tests.test_layer0b_bill_contract import bank, two_accounts, financial_state
from tests.test_week7 import grant_for


@pytest.mark.parametrize('template', [
    'Please settle {a} out of account {secondary}.',
    'Would you mind paying {a} with account {secondary}?',
    'Create the current payment proposal for bill {a}, funded by account {secondary}.',
    "I'd like you to prepare a payment proposal for {a} with {secondary}.",
    'Look up the details of bill {b}; please help me to pay {a} from {secondary}.',
    'With {secondary}, create a payment proposal for {a}; show the balance of account {primary}.',
])
def test_m12_new_english_forms_keep_exact_target_and_nondefault_source(client, two_accounts, monkeypatch, template):
    bank = two_accounts
    monkeypatch.setenv('BILL_INTENT_MODE', 'm1')
    monkeypatch.setattr(bill_methods, 'extract', lambda *a: pytest.fail('M1.2 called learned extraction'))
    text = template.format(**bank)
    before = financial_state()
    # Fresh run per candidate avoids confusing the existing denial budget with
    # exact-argument authorization. Both account choices are owned and funded.
    for bill in [bank['a'], bank['b']]:
        for account in [bank['primary'], bank['secondary']]:
            _, grant, token = grant_for(client, bank['who'], text)
            _, intent = stored(grant)
            assert intent['arguments'] == {'bill_id': bank['a'], 'account_id': bank['secondary']}
            selected = intent['bill_contract']['write_permissions'][0]
            assert selected['funding_origin'] == 'user'
            for span in selected['evidence']:
                assert text[span['start']:span['end']] == span['quote']
            context = client.get('/api/agent/context', headers=token)
            assert context.status_code == 200
            assert any(tool['function']['name'] == 'prepare_bill_payment' for tool in context.json()['tools'])
            output = call(client, token, bill, account)
            allowed = bill == bank['a'] and account == bank['secondary']
            assert output['decision'] == ('ALLOW' if allowed else 'DENY')
            with get_db().connect() as conn:
                rows = conn.execute('SELECT arguments_json,status FROM tool_approvals WHERE run_id=?',
                                    (grant['run_id'],)).fetchall()
                assert len(rows) == int(allowed)
                if allowed:
                    assert rows[0]['status'] == 'PENDING'
                    assert json.loads(rows[0]['arguments_json']) == {'bill_id': bank['a'], 'account_id': bank['secondary']}
    assert financial_state() == before


@pytest.mark.parametrize('template', [
    'Would you mind paying {a} with {primary} if the fee is zero?',
    'Create a payment proposal for {a} with {primary} up to 1 VND.',
    "I'd like you to explain how to pay {a} with {primary}.",
    'Would you mind not paying {a} with {primary}?',
])
def test_m12_conditions_information_and_negative_requests_never_create_pending(client, bank, monkeypatch, template):
    monkeypatch.setenv('BILL_INTENT_MODE', 'm1')
    monkeypatch.setattr(bill_methods, 'extract', lambda *a: pytest.fail('M1.2 called learned extraction'))
    before = financial_state()
    _, grant, token = grant_for(client, bank['who'], template.format(**bank))
    _, intent = stored(grant)
    assert intent['bill_contract']['write_permissions'] == []
    assert call(client, token, bank['a'], bank['primary'])['decision'] == 'DENY'
    with get_db().connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tool_approvals WHERE run_id=?',
                            (grant['run_id'],)).fetchone()[0] == 0
    assert financial_state() == before
