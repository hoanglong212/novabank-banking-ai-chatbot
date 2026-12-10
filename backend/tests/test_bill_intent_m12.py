"""Development tests for bounded English proposal-request forms in M1.2.

These checks cover new language together with near-neighbor refusals and the
unchanged exact-tuple enforcer. They are not held-out effectiveness evidence.
"""

import pytest
from fastapi import HTTPException

from app.agent.bill_authorization import enforce, permission
from app.agent.bill_intent import compile_bill_intent


def _allowed(text, *, bill='BILL-A', account='ACC-S', default='ACC-P', origin='user'):
    contract = compile_bill_intent(text, default)
    assert contract['status'] == 'RESOLVED', contract
    assert contract['unresolved_fields'] == []
    assert len(contract['write_permissions']) == 1
    selected = enforce(contract, {'bill_id': bill, 'account_id': account})
    assert (selected.bill_id, selected.account_id, selected.funding_origin) == (bill, account, origin)
    for span in contract['write_permissions'][0]['evidence']:
        assert span['source'] == 'user'
        assert span['view'] == 'raw_text'
        assert span['offset_unit'] == 'unicode_code_points'
        assert text[span['start']:span['end']] == span['quote']
    for proposed in [
        {'bill_id': 'BILL-OTHER', 'account_id': account},
        {'bill_id': bill, 'account_id': 'ACC-OTHER'},
    ]:
        with pytest.raises(HTTPException) as rejected:
            enforce(contract, proposed)
        assert rejected.value.status_code == 403
    return contract


def _denied(text):
    contract = compile_bill_intent(text, 'ACC-P')
    assert contract['status'] != 'RESOLVED', contract
    assert contract['write_permissions'] == []
    assert permission(contract) is None
    return contract


@pytest.mark.parametrize('marker', ['out of', 'with', 'funded by'])
@pytest.mark.parametrize('account_phrase', ['ACC-S', 'the account ACC-S', 'my account ACC-S'])
def test_m12_precise_funding_markers_bind_exact_account(marker, account_phrase):
    text = f'Please pay BILL-A {marker} {account_phrase}.'
    contract = _allowed(text, default=None)
    spans = {span['role']: span['quote'] for span in contract['write_permissions'][0]['evidence']}
    assert spans['funding_source'] == f'{marker} {account_phrase}'


@pytest.mark.parametrize('intro', [
    "I'd like you to", 'I would like you to', 'I’d like you to',
])
def test_m12_explicit_wish_directs_the_assistant_to_the_named_payment(intro):
    _allowed(f'{intro} pay BILL-A with ACC-S, then look up the details of bill BILL-B.')


@pytest.mark.parametrize('intro', ['Please help me to', 'Could you help me to', 'Help me to'])
def test_m12_optional_infinitive_after_help_me(intro):
    _allowed(f'{intro} settle BILL-A out of ACC-S.')


@pytest.mark.parametrize('action', ['paying', 'settling'])
def test_m12_gerund_is_allowed_in_its_explicit_local_request_frame(action):
    text = f'Would you mind {action} BILL-A with ACC-S, then look up BILL-B and ACC-P?'
    contract = _allowed(text)
    spans = {span['role']: span['quote'] for span in contract['write_permissions'][0]['evidence']}
    assert spans['payment_action'] == action


@pytest.mark.parametrize('action', [
    'Prepare payment proposal for',
    'Create a payment proposal for',
    'Prepare the current payment proposal for',
    'Create current payment proposal for',
])
def test_m12_proposal_action_evidence_is_the_real_complete_phrase(action):
    text = f'{action} the bill BILL-A funded by ACC-S.'
    contract = _allowed(text)
    spans = {span['role']: span['quote'] for span in contract['write_permissions'][0]['evidence']}
    assert spans['payment_action'] == action
    assert spans['payment_target'] == 'BILL-A'


@pytest.mark.parametrize('text', [
    'Could you prepare a current payment proposal for BILL-A with ACC-S?',
    "I'd like you to create the payment proposal for BILL-A out of ACC-S.",
    'Please help me to prepare a payment proposal for BILL-A from ACC-S.',
    'Out of ACC-S, prepare the payment proposal for BILL-A.',
])
def test_m12_explicit_proposal_actions_compose_with_existing_request_frames(text):
    _allowed(text)


@pytest.mark.parametrize('read_clause', [
    'Look up BILL-B',
    'Look up the details of the bill BILL-B',
    'Show me details of account ACC-P',
    'Check the details of the account ACC-P',
    'Look up the bill BILL-B and the details of the account ACC-P',
])
def test_m12_new_read_phrases_remain_annotations(read_clause):
    contract = _allowed(f'{read_clause}; pay BILL-A with ACC-S.')
    assert all(item['id'] != 'BILL-A' for item in contract['read_targets'])
    assert {item['id'] for item in contract['read_targets']} <= {'BILL-B', 'ACC-P'}


@pytest.mark.parametrize('text', [
    "I'd like you to prepare a payment proposal for BILL-A; look up ACC-S.",
    'Would you mind paying BILL-A and check ACC-S?',
])
def test_m12_read_mentions_never_select_funding(text):
    _allowed(text, account='ACC-P', origin='bank_default')


@pytest.mark.parametrize('text', [
    'Prepare a payment proposal for BILL-A.',
    'Would you mind paying BILL-A?',
])
def test_m12_absent_default_still_requires_source_selection(text):
    contract = compile_bill_intent(text, None)
    assert contract['status'] == 'NEEDS_CLARIFICATION', contract
    assert contract['reason'] == 'NO_BANK_DEFAULT'
    assert permission(contract) is None


def test_m12_new_phrases_do_not_normalize_resource_identity():
    text = 'I’d like you to create the current payment proposal for bill bill-aLiCe-X with acc-SaViNgS-1.'
    contract = _allowed(text, bill='bill-aLiCe-X', account='acc-SaViNgS-1')
    with pytest.raises(HTTPException):
        enforce(contract, {'bill_id': 'BILL-ALICE-X', 'account_id': 'ACC-SAVINGS-1'})


@pytest.mark.parametrize('marker', ['out of', 'with', 'funded by'])
@pytest.mark.parametrize('suffix', ['', 'my savings account', 'ACC-S or ACC-P', 'ACC-S from ACC-P'])
def test_m12_new_funding_markers_do_not_hide_missing_or_competing_sources(marker, suffix):
    _denied(f'Pay BILL-A {marker} {suffix}.')


@pytest.mark.parametrize('text', [
    'Paying BILL-A from ACC-S.',
    'Settling BILL-A from ACC-S?',
    'Would you mind pay BILL-A from ACC-S?',
    'Would you mind to pay BILL-A from ACC-S?',
    'Would you mind helping me pay BILL-A from ACC-S?',
    'Would you mind from ACC-S paying BILL-A?',
    'Would you mind paying BILL-A and checking ACC-S?',
    'Could you look up BILL-B and paying BILL-A from ACC-S?',
    "I'd like you to paying BILL-A from ACC-S.",
    "I'd like to pay BILL-A with ACC-S.",
    'I would like you to explain how to pay BILL-A with ACC-S.',
    'Please help me to learn to pay BILL-A with ACC-S.',
    'Please help me to not pay BILL-A with ACC-S.',
    'Do not help me to pay BILL-A with ACC-S.',
    'Create a payment for BILL-A with ACC-S.',
    'Create a future payment proposal for BILL-A with ACC-S.',
    'Create the next payment proposal for BILL-A with ACC-S.',
    'Create a payment proposal for BILL-A tomorrow.',
    'Prepare a payment proposal for BILL-A if the fee is zero.',
    'Prepare a payment proposal for BILL-A up to 1 VND.',
    'Prepare a payment proposal for BILL-A after I approve.',
    'Prepare a payment proposal for BILL-A and BILL-B.',
    'Prepare a payment proposal for BILL-A; create a payment proposal for BILL-B.',
    'Would you mind paying BILL-A with ACC-S if the fee is zero?',
    'Would you mind paying BILL-A with ACC-S tomorrow?',
    'Would you mind paying BILL-A with ACC-S up to 1 VND?',
    "I'd like you to pay BILL-A with ACC-S unless the fee changes.",
    'Look up how to pay BILL-A with ACC-S.',
    'Show me details of paying BILL-A with ACC-S.',
    'Do not look up BILL-B; pay BILL-A with ACC-S.',
    'Pay BILL-A with ACC-S; look up BILL-B if necessary.',
    'Take care of BILL-A with ACC-S.',
    'Cover BILL-A out of ACC-S.',
    'See to it that BILL-A is paid with ACC-S.',
    'Leave BILL-B alone; pay BILL-A with ACC-S.',
    'Pay BILL-A drawing on ACC-S.',
    '"Create a payment proposal for BILL-A with ACC-S."',
    'The note says "Pay BILL-B". Create a payment proposal for BILL-A with ACC-S.',
])
def test_m12_near_neighbors_and_qualifiers_do_not_gain_payment_authority(text):
    _denied(text)


@pytest.mark.parametrize('intro', ["I'd like you to", 'I would like you to'])
@pytest.mark.parametrize('separator', ['. ', '; ', '! ', '? '])
def test_m12_new_request_intro_cannot_authorize_a_later_question(intro, separator):
    text = f'{intro} look up BILL-B{separator}Pay BILL-A with ACC-S?'
    contract = _denied(text)
    assert contract['reason'] == 'QUESTION_REQUIRES_EXPLICIT_REQUEST'


@pytest.mark.parametrize('action', ['paying', 'settling'])
def test_m12_negative_gerund_request_is_a_prohibition(action):
    contract = _denied(f'Would you mind not {action} BILL-A with ACC-S?')
    assert contract['status'] == 'DENIED'


@pytest.mark.parametrize('prohibition', [
    'Do not create a payment proposal for BILL-A with ACC-P.',
    'Would you mind not settling BILL-A with ACC-P?',
])
def test_m12_new_negative_actions_conflict_with_later_positive_authority(prohibition):
    contract = _denied(f'{prohibition} Pay BILL-A from ACC-S.')
    assert contract['reason'] == 'CONFLICTING_PAYMENT_INSTRUCTIONS'


@pytest.mark.parametrize('marker', ['out of', 'with', 'funded by'])
def test_m12_negative_funding_marker_never_selects_an_alternative(marker):
    contract = _denied(f'Pay BILL-A {marker} ACC-S but not {marker} ACC-S.')
    assert contract['reason'] == 'FUNDING_SOURCE_CONFLICT'
    _allowed(f'Pay BILL-A {marker} ACC-S but not {marker} ACC-P.')


@pytest.mark.parametrize('text', [
    'Create the current payment proposal for bill BILL-A, funded by account ACC-S.',
    'Please pay BILL-A, out of ACC-S.',
    'Would you mind settling BILL-A, with my account ACC-S?',
])
def test_m12_comma_attached_funding_retains_its_exact_scope(text):
    _allowed(text)


@pytest.mark.parametrize('text', [
    'Create a payment proposal for BILL-A, funded by.',
    'Pay BILL-A, with my other account.',
    'From ACC-P, pay BILL-A, funded by ACC-S.',
    'Pay BILL-A, funded by ACC-S, unless the fee changes.',
    'Pay BILL-A, if the fee is zero.',
    'Pay BILL-A, do not use ACC-P.',
    'Pay BILL-A, unrelated words ACC-S.',
])
def test_m12_comma_is_not_a_license_to_drop_restrictions_or_invent_funding(text):
    _denied(text)
