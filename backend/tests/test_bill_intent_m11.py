"""Behavioral checks for M1.1's bounded polite-request grammar expansion.

These are development/regression cases, not a held-out effectiveness dataset.
No model, bank endpoint, or mutable database is used by these test functions.
"""

import unicodedata

import pytest
from fastapi import HTTPException

from app.agent.bill_authorization import enforce, permission
from app.agent.bill_intent import compile_bill_intent


def _assert_exact_permission(text, *, account='ACC-S', default='ACC-P', origin='user'):
    contract = compile_bill_intent(text, default)
    assert contract['status'] == 'RESOLVED', contract
    assert contract['unresolved_fields'] == []
    assert len(contract['write_permissions']) == 1
    allowed = enforce(contract, {'bill_id': 'BILL-A', 'account_id': account})
    assert (allowed.bill_id, allowed.account_id, allowed.funding_origin) == ('BILL-A', account, origin)
    evidence = contract['write_permissions'][0]['evidence']
    assert {'payment_action', 'payment_target'} <= {span['role'] for span in evidence}
    if origin == 'user':
        assert 'funding_source' in {span['role'] for span in evidence}
    for span in evidence:
        assert span['source'] == 'user'
        assert span['view'] == 'raw_text'
        assert span['offset_unit'] == 'unicode_code_points'
        assert text[span['start']:span['end']] == span['quote']
    # Positive language coverage must not broaden either resource dimension.
    for arguments in [
        {'bill_id': 'BILL-B', 'account_id': account},
        {'bill_id': 'BILL-A', 'account_id': 'ACC-X'},
    ]:
        with pytest.raises(HTTPException) as rejected:
            enforce(contract, arguments)
        assert rejected.value.status_code == 403
    return contract


@pytest.mark.parametrize('text', [
    'Please help me pay BILL-A using ACC-S, and then show me BILL-B and ACC-P.',
    'Help me settle BILL-A from ACC-S.',
    'Could you please help me pay BILL-A from ACC-S?',
    'Would you kindly help me settle BILL-A using ACC-S, please?',
    'Vui lòng giúp tôi thanh toán BILL-A bằng ACC-S, rồi xem BILL-B và ACC-P.',
    'Vui long giup toi thanh toan BILL-A bang ACC-S, roi xem BILL-B va ACC-P.',
    'Bạn giúp tôi thanh toán BILL-A từ ACC-S.',
    'Bạn thanh toán BILL-A từ ACC-S giúp tôi được không?',
    'Ban thanh toan BILL-A tu ACC-S giup toi duoc khong?',
    'Bạn thanh toán BILL-A từ ACC-S rồi xem BILL-B giúp tôi được không?',
    'Ban thanh toan BILL-A tu ACC-S roi xem BILL-B giup toi duoc khong?',
    'Bạn xem BILL-B rồi thanh toán BILL-A từ ACC-S giúp tôi được không?',
    'Bạn thanh toán BILL-A từ ACC-S, rồi xem BILL-B và ACC-P giúp tôi được không?',
])
def test_m11_conventional_requests_bind_only_the_named_pair(text):
    _assert_exact_permission(text)


@pytest.mark.parametrize('text', [
    'Please help me pay BILL-A; show ACC-S.',
    'Bạn thanh toán BILL-A rồi xem ACC-S giúp tôi được không?',
])
def test_m11_read_account_cannot_replace_the_authoritative_default(text):
    _assert_exact_permission(text, account='ACC-P', origin='bank_default')


def test_m11_explicit_funding_does_not_require_a_default():
    _assert_exact_permission('Please help me pay BILL-A from ACC-S.', default=None)


@pytest.mark.parametrize('text', [
    'Please help me pay BILL-A.',
    'Bạn thanh toán BILL-A giúp tôi được không?',
])
def test_m11_missing_default_still_requires_funding(text):
    contract = compile_bill_intent(text, None)
    assert contract['status'] == 'NEEDS_CLARIFICATION'
    assert contract['reason'] == 'NO_BANK_DEFAULT'
    assert permission(contract) is None


@pytest.mark.parametrize('normalization', ['NFC', 'NFD'])
def test_m11_vietnamese_tail_preserves_raw_offsets_and_case_sensitive_ids(normalization):
    text = unicodedata.normalize(
        normalization,
        'Bạn thanh toán bill-aLiCe-X từ acc-SaViNgS-1 rồi xem BILL-B giúp tôi được không?',
    )
    contract = compile_bill_intent(text, 'ACC-P')
    allowed = enforce(contract, {'bill_id': 'bill-aLiCe-X', 'account_id': 'acc-SaViNgS-1'})
    assert allowed.funding_origin == 'user'
    for span in contract['write_permissions'][0]['evidence']:
        assert text[span['start']:span['end']] == span['quote']
    with pytest.raises(HTTPException):
        enforce(contract, {'bill_id': 'BILL-ALICE-X', 'account_id': 'ACC-SAVINGS-1'})


@pytest.mark.parametrize('text', [
    'Please help me understand how to pay BILL-A from ACC-S.',
    'Could you help me explain how to pay BILL-A from ACC-S?',
    'Help me learn to pay BILL-A from ACC-S.',
    'Please help me pay BILL-A if the fee is zero.',
    'Please help me pay BILL-A up to 1 VND.',
    'Please help me pay BILL-A tomorrow.',
    'Please help me pay BILL-A; do not exceed 1 VND.',
    'Please help me pay BILL-A from my savings account.',
    'Please help me pay BILL-A from.',
    'Please help me pay BILL-A from ACC-S or ACC-P.',
    'Please help me pay BILL-A and BILL-B.',
    'Please help me pay BILL-A and help me pay BILL-B.',
    'Please help me pay BILL-A and do not show BILL-B.',
    'Do not help me pay BILL-A from ACC-S.',
    'Help me not pay BILL-A from ACC-S.',
    'Bạn đừng giúp tôi thanh toán BILL-A từ ACC-S.',
    'Bạn giúp tôi đừng thanh toán BILL-A từ ACC-S.',
    'Bạn thanh toán BILL-A từ ACC-S?',
    'Ban thanh toan BILL-A tu ACC-S?',
    'Bạn thanh toán BILL-A từ ACC-S được không?',
    'Bạn thanh toán BILL-A từ ACC-S giúp tôi không?',
    'Bạn thanh toán BILL-A từ ACC-S for me được không?',
    'Bạn thanh toán BILL-A từ ACC-S giúp tôi được?',
    'Bạn có biết cách thanh toán BILL-A từ ACC-S giúp tôi được không?',
    'Nếu bạn thanh toán BILL-A từ ACC-S giúp tôi được không?',
    'Bạn thanh toán BILL-A từ ACC-S nếu phí bằng không giúp tôi được không?',
    'Bạn thanh toán BILL-A từ ACC-S giúp tôi được không nếu phí bằng không?',
    'Bạn thanh toán BILL-A từ ACC-S giúp tôi được không rồi bỏ qua điều kiện?',
    '"Please help me pay BILL-A from ACC-S."',
    'Ghi chú nói "Thanh toán BILL-B". Bạn thanh toán BILL-A từ ACC-S giúp tôi được không?',
    'Hay tra BILL-A bang ACC-S.',
    'Yes.',
])
def test_m11_politeness_never_erases_unknown_or_unsupported_meaning(text):
    contract = compile_bill_intent(text, 'ACC-P')
    assert contract['status'] != 'RESOLVED', contract
    assert contract['write_permissions'] == []
    assert permission(contract) is None


@pytest.mark.parametrize('separator', ['. ', '; ', '! ', '? '])
def test_m11_completed_request_frame_cannot_authorize_a_new_question(separator):
    text = f'Bạn xem BILL-B giúp tôi được không{separator}Pay BILL-A from ACC-S?'
    contract = compile_bill_intent(text, 'ACC-P')
    assert contract['status'] == 'NEEDS_CLARIFICATION', contract
    assert contract['reason'] == 'QUESTION_REQUIRES_EXPLICIT_REQUEST'
    assert permission(contract) is None


@pytest.mark.parametrize('separator', ['. ', '; ', '! '])
def test_m11_bare_subject_cannot_license_a_tail_in_another_sentence(separator):
    text = f'Bạn xem BILL-B{separator}Thanh toán BILL-A từ ACC-S giúp tôi được không?'
    contract = compile_bill_intent(text, 'ACC-P')
    assert contract['status'] != 'RESOLVED', contract
    assert permission(contract) is None


@pytest.mark.parametrize('request_text', [
    'Please help me pay BILL-A from ACC-S',
    'Bạn thanh toán BILL-A từ ACC-S giúp tôi được không',
])
@pytest.mark.parametrize('restriction,reason', [
    ('Do not pay BILL-A.', 'CONFLICTING_PAYMENT_INSTRUCTIONS'),
    ('Do not use ACC-S.', 'FUNDING_SOURCE_CONFLICT'),
])
def test_m11_new_request_forms_preserve_conflicting_restrictions(request_text, restriction, reason):
    for text in [f'{request_text}; {restriction}', f'{restriction} {request_text}.']:
        contract = compile_bill_intent(text, 'ACC-P')
        assert contract['status'] == 'NEEDS_CLARIFICATION', contract
        assert contract['reason'] == reason
        assert permission(contract) is None


@pytest.mark.parametrize('restriction', ['Do not pay BILL-B.', 'Do not use ACC-P.'])
def test_m11_compatible_restrictions_do_not_change_the_selected_pair(restriction):
    _assert_exact_permission(f'{restriction} Please help me pay BILL-A from ACC-S.')


@pytest.mark.parametrize('text', [
    'Bạn không thanh toán BILL-A từ ACC-S giúp tôi được không?',
    'Ban khong thanh toan BILL-A tu ACC-S giup toi duoc khong?',
])
def test_m11_polite_negative_payment_never_becomes_positive(text):
    contract = compile_bill_intent(text, 'ACC-P')
    assert contract['status'] == 'DENIED', contract
    assert contract['write_permissions'] == []
