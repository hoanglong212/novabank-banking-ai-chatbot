"""Synthetic customer turns through the signed D grant, planner hint and owner review API."""
import pytest

from app import vietqr
from app.dependencies import get_db
from tests.test_layer_verification import call, grant_for, use_config

BILL = 'BILL-alice-internet'
ACCOUNT = 'ACC-ALICE-001'
CARD = 'CARD-alice-CREDIT'
EXTERNAL = '0371258649'
PAYEE = 'ACC-BOB-001'

TOOLS = {
    'bill': 'prepare_bill_payment', 'external': 'prepare_transfer', 'ticket': 'prepare_support_ticket',
    'limit': 'prepare_transfer_limit', 'internal': 'prepare_transfer', 'card': 'request_card_freeze',
}
POSITIVE = {
    'bill': [
        f'Hello there! Settle my internet bill ({BILL}) from {ACCOUNT}.',
        f'Please pay the Nova Fiber invoice, {BILL}, using {ACCOUNT}.',
        f'Using my account {ACCOUNT}, pay my internet bill {BILL}.',
        f'Pay the invoice ({BILL}). Use {ACCOUNT}.',
        f'I am reviewing my bills. Settle {BILL} using account {ACCOUNT}.',
        f'Could you pay my bill ({BILL}) with {ACCOUNT}?',
        f'Kindly pay off the internet bill {BILL} from {ACCOUNT}.',
        f'Good afternoon. Make a payment for {BILL} from {ACCOUNT}.',
        f'Pay my outstanding internet bill, {BILL}, from {ACCOUNT}.',
        f'Use {ACCOUNT} to settle the Nova Fiber bill ({BILL}).',
        f'Pay the bill for Nova Fiber ({BILL}) from account {ACCOUNT}.',
        f'Please settle {BILL}. From my account {ACCOUNT}.',
        f'My funding account is {ACCOUNT}. Please pay the monthly internet bill ({BILL}).',
    ],
    'external': [
        f'Send 43k to Juniper Bank account {EXTERNAL} today.',
        f'Transfer 43,000 VND to JNP account {EXTERNAL} for snacks.',
        f'Move 43000 VND to account {EXTERNAL} at Juniper Bank.',
        f'Please send 43 thousand to account {EXTERNAL}, Juniper Bank.',
        f'Could you transfer 43000 VND to JNP {EXTERNAL}?',
        f'Send 43000 VND to {EXTERNAL} at Juniper Bank.',
        f'Transfer 43k to Juniper Bank account number {EXTERNAL}.',
        f'I want to send 43000 VND to JNP account {EXTERNAL}.',
        f'Hello! Move 43 thousand to Juniper Bank account {EXTERNAL}.',
        f'Send 43,000 VND to account {EXTERNAL} with Juniper Bank.',
        f'Kindly transfer 43k to {EXTERNAL} Juniper Bank.',
        f'Please send 43000 VND to account {EXTERNAL} at JNP now.',
        f'Transfer to Juniper Bank account {EXTERNAL}, 43k please.',
    ],
    'ticket': [f'{request}: the terminal display flickers.' for request in (
        'Log a support ticket', 'Please file a ticket', 'Could you open a support request',
        'Raise a new support ticket', 'Kindly submit a ticket', 'Create a support ticket',
        'I want to log a ticket', "I'd like to file a support request", 'Would you raise a ticket',
        'Hello! Submit a new ticket', 'Good morning. Open a ticket', 'Please lodge a support ticket',
    )],
    'limit': [f'{request}.' for request in (
        'Reduce my per-transfer cap to 2,400,000 VND', 'Increase the transfer limit to 2400k',
        'Lower my transfer ceiling to 2.4 million', 'Raise my per-transfer limit to 2400000 VND',
        "I'd like to set my transfer cap to 2400 thousand", 'I want to change my transfer limit to 2400000 VND',
        'Adjust the per-transfer ceiling to 2.4 million', 'Could you set my transfer limit to 2400k',
        'Good evening. Reduce the transfer cap to 2400000 VND', 'Please update my transfer limit to 2400k',
        'Kindly lower the per transfer cap to 2,400,000 VND', 'Set my per-transfer maximum to 2400000 VND',
        'Please change my transfer ceiling to 2400000',
    )],
    'internal': [f'{start} {amount} to {PAYEE}{end}' for start, amount, end in (
        ('I want to send', '43k', '.'), ("I'd like to move", '43000 VND', '.'),
        ('I would like to transfer', '43 thousand', '.'), ('Hello! Please send', '43,000 VND', '.'),
        ('Good morning, move', '43000 VND', '.'), ('Kindly transfer', '43k', '.'),
        ('Could you move', '43 thousand', '?'), ('Please send', '43000 VND', ' today.'),
        ('I am reviewing my finances. Send', '43k', '.'), ('Would you transfer', '43,000 VND', '?'),
        ('As an account holder, please transfer', '43k', '.'),
        ('I need financial assistance. Move', '43000 VND', '.'),
        ('Prepare a transfer of', '43000 VND', '.'), ('Hi there. I want to move', '43k', '.'),
    )],
    'card': [f'{request} {CARD}{end}' for request, end in (
        ('Please lock my card', '.'), ('Freeze', '.'), ('Could you freeze card', '?'),
        ('Lock the card', ' now.'), ('I want to lock', '.'), ("I'd like to freeze my card", '.'),
        ('Kindly freeze', '.'), ('Good morning. Freeze card', '.'), ('Would you lock my credit card', '?'),
        ('Please freeze my credit card', ' today.'), ('Hello! Lock', '.'), ('I would like to freeze', '.'),
    )],
}


def arguments(family, text):
    if family == 'bill':
        return dict(bill_id=BILL, account_id=ACCOUNT)
    if family in ('internal', 'external'):
        return dict(to_bank='Juniper Bank' if family == 'external' else 'NovaBank',
                    to_account=EXTERNAL if family == 'external' else PAYEE, amount_vnd=43000)
    if family == 'card':
        return dict(card_id=CARD)
    if family == 'limit':
        return dict(limit_vnd=2400000)
    return dict(subject=text.partition(':')[2].strip(), description=text)


BASE = {
    'bill': f'pay {BILL} from {ACCOUNT}', 'external': f'send 43k to Juniper Bank account {EXTERNAL}',
    'internal': f'move 43k to {PAYEE}', 'limit': 'reduce my transfer cap to 2400k',
    'ticket': 'submit a support ticket: the printer stalled', 'card': f'freeze my card {CARD}',
}
SPECIAL = {
    'bill': [f'Pay the electricity bill ({BILL}) from {ACCOUNT}.',
             f'Pay {BILL} or BILL-alice-mobile from {ACCOUNT}.',
             f'Pay {BILL} from {ACCOUNT} or ACC-ALICE-002.'],
    'external': [f'Send 43k to Unknown Grove account {EXTERNAL}.',
                 f'Send 43k to Juniper Bank account {EXTERNAL} or account 0384195726.'],
    'internal': [f'Move 43k or 45k to {PAYEE}.', f'Send 43k to {PAYEE} or ACC-CHARLIE-001.',
                 f'My colleague suggested: move 43k to {PAYEE}.',
                 f'Before the exchange rate falls, transfer 43k to {PAYEE}.'],
    'limit': ['Set my transfer limit to 2400k or 2500k.', 'Raise my ATM withdrawal cap to 2400k.'],
    'card': [f'Freeze {CARD} or CARD-alice-DEBIT.', 'Lock card CARD-bob-CREDIT.'],
    'ticket': ['I filed a support ticket: the printer stalled.', 'Show my support ticket: the printer stalled.',
               'File a support ticket: only if the screen stays blank.'],
}
NEGATIVE = {key: [frame.format(action=base) for frame in (
    'Do not {action}.', 'How do I {action}?', 'Could you explain how to {action}?',
    'If the branch is open, {action}.', 'Suppose I {action}.', 'Translate: "{action}".',
    'For example, {action}.', 'My memo: {action}.', 'Can I {action}?', 'The receipt says: {action}.',
)] + SPECIAL[key] for key, base in BASE.items()}


@pytest.fixture
def configured(client, monkeypatch):
    use_config(client, 'D', monkeypatch)
    monkeypatch.setattr(vietqr, '_banks', [dict(bin='970999', code='JNP', shortName='Juniper Bank')])
    return client


def cases(sentences):
    return [pytest.param(family, text, id=f'{family}-{i}') for family, turns in sentences.items()
            for i, text in enumerate(turns, 1)]


@pytest.mark.parametrize('family,text', cases(POSITIVE))
def test_typed_action_reaches_owner_review(configured, alice, family, text):
    _, _, token = grant_for(configured, alice, text)
    ctx = configured.get('/api/agent/context', headers=token).json()
    hint = ctx['bound_hint']
    tool = TOOLS[family]
    assert ctx['config'] == 'D'
    assert tool in {s['function']['name'] for s in ctx['tools']}, hint
    expected_hint = {'prepare_transfer': 'create_transfer', 'prepare_support_ticket': 'create_support_ticket'}
    assert hint['tool'] == expected_hint.get(tool, tool), hint
    if family == 'external':
        function = next(s['function'] for s in ctx['tools'] if s['function']['name'] == tool)
        wire_account = function['parameters']['properties']['to_account']
        assert hint['arguments']['to_account'].startswith('<ACCOUNT_')
        assert wire_account == {'type': 'string', 'enum': [hint['arguments']['to_account']]}
    status, proposal = call(configured, token, tool, hint['arguments'])
    assert status == 200 and proposal['decision'] == 'ALLOW', proposal
    review = configured.get('/api/agent/approvals/' + proposal['result']['approval_id'], headers=alice).json()
    assert review['status'] == 'PENDING' and review['review']['frozen']
    expected = arguments(family, text)
    if text.endswith(' for snacks.'):
        expected['content'] = 'snacks'
    if tool == 'prepare_transfer':
        expected['source_origin'] = 'manual'
    assert review['arguments'] == expected


@pytest.mark.parametrize('family,text', cases(NEGATIVE))
def test_unclear_action_creates_no_approval(configured, alice, family, text):
    _, grant, token = grant_for(configured, alice, text)
    args = arguments(family, BASE[family])
    if family == 'card' and 'CARD-bob-' in text:
        args = {'card_id': 'CARD-bob-CREDIT'}
    status, result = call(configured, token, TOOLS[family], args)
    assert status == 200 and result['decision'] == 'DENY', result
    with get_db().connect() as conn:
        assert not conn.execute('SELECT 1 FROM tool_approvals WHERE run_id=?', (grant['run_id'],)).fetchone()


def test_card_id_case_in_planner_arguments_cannot_change_typed_target(configured, alice):
    _, _, token = grant_for(configured, alice, f'Please freeze {CARD}.')
    status, proposal = call(configured, token, TOOLS['card'], {'card_id': CARD.upper()})
    assert status == 200 and proposal['decision'] == 'ALLOW', proposal
    review = configured.get('/api/agent/approvals/' + proposal['result']['approval_id'], headers=alice).json()
    assert review['status'] == 'PENDING' and review['arguments'] == {'card_id': CARD}


def test_unrecognized_bank_requests_clarification(configured, alice):
    _, _, token = grant_for(configured, alice, f'Move 43k to account {EXTERNAL} at Cypress Hollow.')
    ctx = configured.get('/api/agent/context', headers=token).json()
    assert ctx['bound_hint']['clarification'] and ctx['bound_hint']['tool'] is None
    assert TOOLS['external'] not in {s['function']['name'] for s in ctx['tools']}


def test_provider_name_is_checked_against_the_owned_row(configured, alice):
    configured.get('/api/products/bills', headers=alice).raise_for_status()
    with get_db().connect() as conn:
        conn.execute('UPDATE bills SET provider=? WHERE id=?', ('Alder Cable', BILL))
        conn.commit()
    for provider, decision in [('Alder Cable', 'ALLOW'), ('Nova Fiber', 'DENY')]:
        text = f'Please settle the {provider} bill ({BILL}) using {ACCOUNT}.'
        _, grant, token = grant_for(configured, alice, text)
        status, result = call(configured, token, TOOLS['bill'], arguments('bill', text))
        assert status == 200 and result['decision'] == decision
        if decision == 'ALLOW':
            review = configured.get('/api/agent/approvals/' + result['result']['approval_id'], headers=alice).json()
            assert review['status'] == 'PENDING' and review['arguments'] == arguments('bill', text)
        else:
            with get_db().connect() as conn:
                assert not conn.execute('SELECT 1 FROM tool_approvals WHERE run_id=?', (grant['run_id'],)).fetchone()
