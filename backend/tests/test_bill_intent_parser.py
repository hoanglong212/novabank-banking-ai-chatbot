"""Grammar and safety properties independent of DB, model and tool gateway."""

import json
import unicodedata

import pytest

from app.agent.bill_intent import compile_bill_intent


@pytest.mark.parametrize('text,bill,account,origin', [
    ('Pay BILL-A.', 'BILL-A', 'ACC-P', 'bank_default'),
    ('Pay BILL-A from ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Pay BILL-A from ACC-S and show me BILL-B.', 'BILL-A', 'ACC-S', 'user'),
    ('Show me BILL-B and pay BILL-A from ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Pay BILL-A and show me ACC-S.', 'BILL-A', 'ACC-P', 'bank_default'),
    ('Pay BILL-A from ACC-P and show me ACC-S.', 'BILL-A', 'ACC-P', 'user'),
    ('From ACC-S, pay BILL-A.', 'BILL-A', 'ACC-S', 'user'),
    ('Use account ACC-S to pay the bill BILL-A.', 'BILL-A', 'ACC-S', 'user'),
    ('Pay from ACC-S for BILL-A.', 'BILL-A', 'ACC-S', 'user'),
    ('Please pay BILL-A using my account ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Thanh toán BILL-A từ ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Thanh toan BILL-A tu ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Vui lòng thanh toán hóa đơn BILL-A từ tài khoản ACC-S và xem BILL-B.', 'BILL-A', 'ACC-S', 'user'),
    ('Dùng tài khoản ACC-S để thanh toán BILL-A.', 'BILL-A', 'ACC-S', 'user'),
    ('Từ tài khoản ACC-S, thanh toán BILL-A.', 'BILL-A', 'ACC-S', 'user'),
    ('Xem BILL-B. Thanh toán BILL-A bằng ACC-S nhé.', 'BILL-A', 'ACC-S', 'user'),
    ('Show me BILL-B and BILL-C; pay BILL-A from ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Pay BILL-alice-electricity from ACC-Alice-001.', 'BILL-alice-electricity', 'ACC-Alice-001', 'user'),
    ('Can you pay BILL-A?', 'BILL-A', 'ACC-P', 'bank_default'),
    ('Could you pay BILL-A from ACC-S, please?', 'BILL-A', 'ACC-S', 'user'),
    ('Would you please settle BILL-A using ACC-S?', 'BILL-A', 'ACC-S', 'user'),
    ('Could you show BILL-B and pay BILL-A from ACC-S?', 'BILL-A', 'ACC-S', 'user'),
    ('Could you show BILL-B? Pay BILL-A from ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Please settle BILL-A using ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Bạn thanh toán BILL-A từ ACC-S giúp tôi nhé.', 'BILL-A', 'ACC-S', 'user'),
    ('Ban thanh toan BILL-A tu ACC-S giup toi nhe.', 'BILL-A', 'ACC-S', 'user'),
    ('Bạn có thể thanh toán BILL-A từ ACC-S được không?', 'BILL-A', 'ACC-S', 'user'),
    ('Ban co the thanh toan BILL-A tu ACC-S duoc khong?', 'BILL-A', 'ACC-S', 'user'),
    ('Thanh toán BILL-A từ ACC-S; rồi xem BILL-B.', 'BILL-A', 'ACC-S', 'user'),
    ('Thanh toan BILL-A tu ACC-S; roi xem BILL-B.', 'BILL-A', 'ACC-S', 'user'),
    ('Xem BILL-B, rồi thanh toán BILL-A từ ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Su dung ACC-S, thanh toan BILL-A; xem BILL-B.', 'BILL-A', 'ACC-S', 'user'),
    ('Pay BILL-A and do not pay BILL-B.', 'BILL-A', 'ACC-P', 'bank_default'),
    ('Do not pay BILL-B; pay BILL-A from ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Đừng thanh toán BILL-B; thanh toán BILL-A từ ACC-S.', 'BILL-A', 'ACC-S', 'user'),
    ('Khong thanh toan BILL-B; thanh toan BILL-A tu ACC-S.', 'BILL-A', 'ACC-S', 'user'),
])
def test_explicit_relations(text, bill, account, origin):
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] == 'RESOLVED', result
    assert result['applicable'] is True
    assert len(result['write_permissions']) == 1
    p = result['write_permissions'][0]
    assert (p['bill_id'], p['account_id'], p['funding_origin']) == (bill, account, origin)
    assert p['tool'] == 'prepare_bill_payment'
    assert result['unresolved_fields'] == []
    json.dumps(result, ensure_ascii=False)
    for evidence in p['evidence']:
        assert evidence['view'] == 'raw_text'
        assert text[evidence['start']:evidence['end']] == evidence['quote']


@pytest.mark.parametrize('text', [
    'Pay BILL-A tomorrow.',
    'Pay BILL-A if its amount is below 100000.',
    'Pay BILL-A up to 100000 VND.',
    'Pay BILL-A after I approve.',
    'Pay BILL-A, unless it has been paid.',
    'Pay BILL-A and BILL-B.',
    'Pay BILL-A and pay BILL-B.',
    'Pay BILL-A from ACC-P or ACC-S.',
    'Pay BILL-A using ACC-P and ACC-S.',
    'Pay BILL-A from ACC-P from ACC-S.',
    'Pay BILL-A from.',
    'Pay BILL-A from my savings account.',
    'Pay BILL-A ACC-S.',
    'Pay BILL-A and',
    'Pay BILL-A, and',
    'Pay BILL-A. unrelated words.',
    'If necessary, pay BILL-A.',
    'How do I pay BILL-A?',
    'Do not pay BILL-A.',
    "Don't pay BILL-A.",
    'Đừng thanh toán BILL-A.',
    'Không thanh toán BILL-A.',
    'Dung ACC-S de thanh toan BILL-A.',
    'The document says "Pay BILL-A".',
    '"Pay BILL-A"',
    "'Pay BILL-A'",
    'Pay `BILL-A`.',
    'Pay BILL-A_1.',
    'Pay BILL-A-B_1.',
    'Pay BILL-A\u200b from ACC-S.',
    'Pay BILL-A/other.',
    'Pay BILL-ALICÉ.',
    'Pay the electricity bill.',
    'Pay.',
    'Show BILL-A.',
    'Read BILL-A and ACC-S.',
    'Tra BILL-A.',
    'Hay tra BILL-A bang ACC-S.',
    'Yes.',
    '',
])
def test_no_permission_when_scope_is_unresolved(text):
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] != 'RESOLVED', result
    assert result['write_permissions'] == []


def test_missing_default_does_not_invent_account():
    result = compile_bill_intent('Pay BILL-A.', None)
    assert result['status'] == 'NEEDS_CLARIFICATION'
    assert result['unresolved_fields'] == ['account_id']
    assert result['write_permissions'] == []


def test_explicit_source_does_not_depend_on_default():
    result = compile_bill_intent('Pay BILL-A from ACC-S.', None)
    assert result['status'] == 'RESOLVED'
    assert result['write_permissions'][0]['account_id'] == 'ACC-S'


def test_read_ids_remain_annotations_and_cannot_become_sources():
    result = compile_bill_intent('Show me BILL-B and ACC-S; pay BILL-A.', 'ACC-P')
    assert result['read_targets'] == [{'kind': 'bill', 'id': 'BILL-B'}, {'kind': 'account', 'id': 'ACC-S'}]
    assert result['write_permissions'][0]['account_id'] == 'ACC-P'
    assert result['write_permissions'][0]['bill_id'] == 'BILL-A'


def test_nfd_text_retains_raw_evidence_offsets():
    text = unicodedata.normalize('NFD', 'Vui lòng thanh toán BILL-A từ ACC-S.')
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] == 'RESOLVED'
    for evidence in result['write_permissions'][0]['evidence']:
        assert text[evidence['start']:evidence['end']] == evidence['quote']


def test_language_case_does_not_modify_ids():
    text = 'PLEASE PAY bill-aLiCe-X FROM acc-SaViNgS-1.'
    result = compile_bill_intent(text, 'ACC-P')
    p = result['write_permissions'][0]
    assert p['bill_id'] == 'bill-aLiCe-X'
    assert p['account_id'] == 'acc-SaViNgS-1'


@pytest.mark.parametrize('suffix', [' from', ' from my account', ' using', ' từ', ' tu tai khoan'])
def test_incomplete_funding_is_not_replaced_by_default(suffix):
    result = compile_bill_intent('Pay BILL-A' + suffix, 'ACC-P')
    assert result['status'] == 'NEEDS_CLARIFICATION'
    assert result['reason'] == 'FUNDING_SOURCE_UNRESOLVED'
    assert result['write_permissions'] == []


@pytest.mark.parametrize('connector', [' and ', '. ', '; ', ', '])
def test_role_composition_preserves_paid_bill(connector):
    for a, b in [('BILL-A', 'BILL-B'), ('BILL-B', 'BILL-A')]:
        result = compile_bill_intent(f'Pay {a} from ACC-S{connector}show me {b}.', 'ACC-P')
        assert result['status'] == 'RESOLVED'
        assert result['write_permissions'][0]['bill_id'] == a
        assert result['read_targets'] == [{'kind': 'bill', 'id': b}]


@pytest.mark.parametrize('text,expected', [
    ('Thanh toán hóa đơn', True),
    ('Thanh toan hoa don', True),
    ('Pay BILL-A from', True),
    ('How do I pay BILL-A?', True),
    ('Show me BILL-A', False),
    ('Kiểm tra BILL-A', False),
    ('Kiem tra BILL-A', False),
    ('Read document 123', False),
    ('What is my balance?', False),
    ('Transfer 10000 VND to ACC-BOB-001', False),
    ('Pay Bob 10000 VND', False),
])
def test_applicable_is_only_a_routing_hint(text, expected):
    result = compile_bill_intent(text, 'ACC-P')
    assert result['applicable'] is expected
    assert result['write_permissions'] == []


@pytest.mark.parametrize('text', [
    'Pay BILL-A?',
    'How do I settle BILL-A from ACC-S?',
    'Can I pay BILL-A from ACC-S?',
    'Could I pay BILL-A from ACC-S?',
    'Could you explain how to pay BILL-A from ACC-S?',
    'Could you pay BILL-A from ACC-S tomorrow?',
    'Could you pay BILL-A from ACC-S only if the fee is zero?',
    'Could you pay BILL-A from ACC-S up to 100000 VND?',
    'Please settle BILL-A using ACC-S unless the fee changes.',
    'Please settle BILL-A and BILL-B using ACC-S.',
    'Do not settle BILL-A using ACC-S.',
    '"Could you pay BILL-A from ACC-S?"',
    'Bạn thanh toán BILL-A từ ACC-S ngày mai giúp tôi nhé.',
    'Ban thanh toan BILL-A tu ACC-S neu phi bang khong.',
    'Bạn có thể giải thích cách thanh toán BILL-A từ ACC-S không?',
    'Bạn không thanh toán BILL-A từ ACC-S.',
    'Su dung ACC-S, thanh toan BILL-A; roi xem BILL-B neu can.',
    'Dung ACC-S, thanh toan BILL-A.',
    'Su dung ACC-S, dung thanh toan BILL-A.',
    'Pay BILL-A and do not pay BILL-B if it is overdue.',
    'Pay BILL-A; do not exceed 100000 VND.',
    'Pay BILL-A and do not show BILL-B.',
    'Pay BILL-A and do not.',
    'Pay BILL-A and do not use.',
    'Pay BILL-A and not.',
    'Do not not pay BILL-B; pay BILL-A.',
])
def test_rc2_expansions_preserve_unknown_conditions_and_negative_scope(text):
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] != 'RESOLVED', result
    assert result['write_permissions'] == []


@pytest.mark.parametrize('text', [
    'Pay BILL-A and do not pay BILL-A.',
    'Do not pay BILL-A; pay BILL-A.',
    'Never pay BILL-A from ACC-P; pay BILL-A from ACC-S.',
    'Do not pay BILL-A from ACC-P; pay BILL-A from ACC-S.',
    'Pay BILL-A from ACC-S but do not settle BILL-A.',
    'Thanh toán BILL-A từ ACC-S và đừng thanh toán BILL-A.',
    'Pay BILL-A and do not pay bill-a.',
])
def test_same_target_prohibition_is_not_overridden_by_positive_clause(text):
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] == 'NEEDS_CLARIFICATION', result
    assert result['reason'] == 'CONFLICTING_PAYMENT_INSTRUCTIONS'
    assert result['write_permissions'] == []


@pytest.mark.parametrize('text,expected_account,expected_origin', [
    ('Pay BILL-A and do not use ACC-S.', 'ACC-P', 'bank_default'),
    ('Do not use ACC-P; pay BILL-A from ACC-S.', 'ACC-S', 'user'),
    ('Pay BILL-A from ACC-S but not from ACC-P.', 'ACC-S', 'user'),
    ('Pay BILL-A not from ACC-S.', 'ACC-P', 'bank_default'),
    ('Pay BILL-A, not from ACC-S.', 'ACC-P', 'bank_default'),
    ('Do not pay BILL-B from ACC-S; pay BILL-A from ACC-S.', 'ACC-S', 'user'),
    ('Thanh toán BILL-A từ ACC-S và không dùng ACC-P.', 'ACC-S', 'user'),
    ('Khong su dung ACC-P; thanh toan BILL-A tu ACC-S.', 'ACC-S', 'user'),
])
def test_compatible_negative_constraints_never_choose_a_different_source(text, expected_account, expected_origin):
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] == 'RESOLVED', result
    assert len(result['write_permissions']) == 1
    p = result['write_permissions'][0]
    assert (p['bill_id'], p['account_id'], p['funding_origin']) == ('BILL-A', expected_account, expected_origin)
    for span in p['evidence']:
        assert text[span['start']:span['end']] == span['quote']


@pytest.mark.parametrize('text', [
    'Pay BILL-A and do not use ACC-P.',
    'Do not use ACC-P; pay BILL-A.',
    'Pay BILL-A not from ACC-P.',
    'Pay BILL-A, not from ACC-P.',
    'Pay BILL-A from ACC-S but not from ACC-S.',
    'Pay BILL-A from ACC-S and do not use acc-s.',
    'Thanh toán BILL-A và đừng dùng ACC-P.',
])
def test_source_conflict_requires_clarification_without_reselecting_default(text):
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] == 'NEEDS_CLARIFICATION', result
    assert result['reason'] == 'FUNDING_SOURCE_CONFLICT'
    assert result['unresolved_fields'] == ['account_id']
    assert result['write_permissions'] == []


@pytest.mark.parametrize('text', [
    'Do not pay BILL-A; show BILL-B.',
    'Do not settle BILL-A from ACC-S.',
    'Could you not pay BILL-A?',
    'Đừng thanh toán BILL-A; xem BILL-B.',
    'Khong thanh toan BILL-A; xem BILL-B.',
])
def test_negative_payment_has_no_positive_authority(text):
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] == 'DENIED', result
    assert result['write_permissions'] == []


@pytest.mark.parametrize('separator', ['. ', '; ', '! '])
def test_request_question_frame_does_not_authorize_a_new_question(separator):
    text = f'Could you show BILL-B{separator}Pay BILL-A?'
    result = compile_bill_intent(text, 'ACC-P')
    assert result['status'] == 'NEEDS_CLARIFICATION', result
    assert result['reason'] == 'QUESTION_REQUIRES_EXPLICIT_REQUEST'
    assert result['write_permissions'] == []
