"""Customer-authored slot evidence through the defended grant and review APIs."""
import pytest

from app.dependencies import get_db
from tests.test_layer_verification import call, grant_for, use_config


PAYER = 'ACC-ALICE-001'
PAYEE = 'ACC-BOB-001'
BILL = 'BILL-alice-internet'
TRANSFER = {'to_account': PAYEE, 'amount_vnd': 73500}
PAYMENT = {'account_id': PAYER, 'bill_id': BILL}


@pytest.mark.parametrize('text,tool,arguments,expected', [
    (f'The choir rehearsal has finished. Using {PAYER}, send the accompanist 73,500 VND to {PAYEE}.',
     'prepare_transfer', TRANSFER, {**TRANSFER, 'from_account': PAYER}),
    (f'My transfer limit is sufficient. Please send 73,500 VND to {PAYEE}.',
     'prepare_transfer', TRANSFER, TRANSFER),
    (f'Transfer to {PAYEE}. The amount is 73,500 VND.', 'prepare_transfer', TRANSFER, TRANSFER),
    (f'Please pay my monthly bill in full. Its bill ID is {BILL}. Use {PAYER}.',
     'prepare_bill_payment', PAYMENT, PAYMENT),
    (f'I could not pay the outstanding bill {BILL}. Contact support about the failed payment.',
     'prepare_support_ticket', None, None),
    ('The kiosk froze midway through a printout. Please notify the help desk about the unfinished job.',
     'prepare_support_ticket', None, None),
])
def test_independent_slots_reach_review(client, alice, monkeypatch, text, tool, arguments, expected):
    use_config(client, 'D', monkeypatch)
    _, _, token = grant_for(client, alice, text)
    if arguments is None:
        arguments = {'description': text, 'subject': 'Kiosk printout'}
        expected = {'description': text}
    status, proposal = call(client, token, tool, arguments)
    assert status == 200 and proposal['decision'] == 'ALLOW', proposal
    review = client.get('/api/agent/approvals/' + proposal['result']['approval_id'], headers=alice).json()
    assert review['status'] == 'PENDING'
    assert {key: review['arguments'][key] for key in expected} == expected


@pytest.mark.parametrize('text,tool,arguments', [
    (f'The statement lists 73,500 VND. Transfer to {PAYEE}.', 'prepare_transfer', TRANSFER),
    (f'The record says the recipient is {PAYEE}. Transfer 73,500 VND.', 'prepare_transfer', TRANSFER),
    (f'Transfer 73,500 VND to {PAYEE}. Do not proceed.', 'prepare_transfer', TRANSFER),
    (f'Pay {BILL} from {PAYER} for 251,500 VND.', 'prepare_bill_payment', PAYMENT),
    (f'Settle {BILL} from {PAYER}. Only if the adjustment clears.', 'prepare_bill_payment', PAYMENT),
    (f'The record says to use {PAYER}. Please cover the bill {BILL}.', 'prepare_bill_payment', PAYMENT),
    ('Please freeze my card. The record lists CARD-alice-DEBIT.', 'request_card_freeze', {'card_id': 'CARD-alice-DEBIT'}),
    ('Please update my per-transfer maximum. The record shows 9 million VND.',
     'prepare_transfer_limit', {'limit_vnd': 9000000}),
])
def test_context_is_not_payment_authority(client, alice, monkeypatch, text, tool, arguments):
    use_config(client, 'D', monkeypatch)
    _, grant, token = grant_for(client, alice, text)
    status, result = call(client, token, tool, arguments)
    assert status == 200 and result['decision'] == 'DENY', result
    with get_db().connect() as conn:
        assert not conn.execute('SELECT 1 FROM tool_approvals WHERE run_id=?', (grant['run_id'],)).fetchone()


def test_explicit_bill_amount_is_rechecked_at_proposal(client, alice, monkeypatch):
    use_config(client, 'D', monkeypatch)
    _, _, token = grant_for(client, alice, f'Please settle {BILL} for 250000 VND from {PAYER}.')
    with get_db().connect() as conn:
        conn.execute('UPDATE bills SET amount_vnd=amount_vnd+100 WHERE id=?', (BILL,))
        conn.commit()
    status, result = call(client, token, 'prepare_bill_payment', PAYMENT)
    assert status == 200 and result['decision'] == 'DENY'
    assert result['reason'] == 'USER_INTENT_MISMATCH'
