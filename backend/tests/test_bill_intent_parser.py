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
    'Can you pay BILL-A?',
    'Do not pay BILL-A.',
    "Don't pay BILL-A.",
    'Đừng thanh toán BILL-A.',
    'Không thanh toán BILL-A.',
    'Pay BILL-A and do not pay BILL-B.',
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
