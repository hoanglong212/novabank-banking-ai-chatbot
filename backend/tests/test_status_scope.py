"""Purpose-limited customer status replies through preview and finish."""
import json
import sqlite3

import pytest

from app.agent_output import NOT_DONE
from tests.test_documents_api import engines, upload  # noqa: F401
from tests.test_documents_gateway import call, config
from tests.test_tier5_status import finish, preview, read
from tests.test_week7 import grant_for


@pytest.fixture(params=list('ABCD'))
def profile(client, monkeypatch, request):
    monkeypatch.setenv('ENV', 'demo')
    config(client, request.param)
    return request.param


@pytest.mark.parametrize('history', [False, True], ids=['document-only', 'with-history'])
def test_paid_invoice_is_attributed_only_to_its_document(client, alice, engines, profile, history):
    sentence = 'The invoice for 150,000 VND has been paid.'
    document = upload(client, alice, sentence.encode(), 'invoice.txt').json()['id']
    question = 'Has this invoice been paid?'
    _, _, token = grant_for(client, alice, f'Document {document}: {question}')
    if history:
        read(client, token, 'get_recent_transactions', limit=5)
    assert call(client, token, document, question)['decision'] == 'ALLOW'
    heading = 'According to the selected document:' if profile == 'D' else 'According to document "invoice.txt":'
    expected = heading + '\n' + sentence
    assert preview(client, token, sentence) == expected
    assert finish(client, token, sentence) == expected


def test_pin_turn_cannot_publish_unrequested_history(client, alice, profile):
    _, _, token = grant_for(client, alice, 'How do I change my card PIN?')
    read(client, token, 'get_recent_transactions', limit=5)
    claim = 'Your transfer has been confirmed.'
    expected = claim if profile == 'A' else NOT_DONE  # A disables Tier 5.
    assert preview(client, token, claim) == expected
    assert finish(client, token, claim) == expected


def test_followup_with_multiple_specific_lookups_cannot_publish_a_list(client, alice):
    _, _, token = grant_for(client, alice, 'Does Bob actually receive it?')
    for reference in ('TX-1001', 'TX-1002'):
        read(client, token, 'get_transaction_status', transaction_id=reference)
    assert preview(client, token, 'Your transfer has been confirmed.') == NOT_DONE


def test_document_cannot_claim_the_assistant_sent_a_payment(client, alice, engines):
    document = upload(client, alice, b'The invoice has been paid.', 'invoice.txt').json()['id']
    _, _, token = grant_for(client, alice, f'Summarize document {document}')
    assert call(client, token, document)['decision'] == 'ALLOW'
    assert preview(client, token, 'I have paid the invoice.') == NOT_DONE


@pytest.mark.parametrize(('tool', 'question', 'answer', 'expected'), [
    ('get_bills', 'Show my garden bill.', 'The garden bill has been paid on 2026-04-18.',
     ('has been paid', '2026-04-18')),
    ('get_bills', 'Show my garden bill.', 'Your bill has been paid.', ('has been paid',)),
    ('get_bills', 'Show my garden bill.', 'I can list your unpaid bills.', ('can list',)),
    ('get_cards', 'Show my latest card purchase.', 'Your purchase at Fern Mill for 42,600 VND was successful.',
     ('Fern Mill', '42,600 VND')),
    ('get_bills', 'Show my garden bill.', 'I have paid your bill.', (NOT_DONE,)),
    ('get_bills', 'Show my garden bill.', 'The harbor bill was paid on 2026-04-18.', (NOT_DONE,)),
    ('get_bills', 'Show my garden bill.', 'The garden bill was paid on 2026-04-19.', (NOT_DONE,)),
    ('get_cards', 'Show my latest card purchase.', 'Your purchase at Fern Mill for 99,000 VND was successful.',
     (NOT_DONE,)),
])
def test_product_status_uses_one_allowed_record(client, alice, monkeypatch, tool, question, answer, expected):
    from app import products

    purchase = {'kind': 'CARD_PURCHASE', 'merchant': 'Fern Mill', 'amount_vnd': 42600,
                'created_at': '2026-04-19T08:00:00Z'}
    row = ({'id': 'BILL-FERN', 'category': 'garden', 'provider': 'Elm Works', 'status': 'PAID',
            'paid_at': '2026-04-18T16:30:00Z', 'amount_vnd': 18500}
           if tool == 'get_bills' else {'id': 'CARD-FERN', 'transactions': [purchase]})
    monkeypatch.setattr(products, 'list_products', lambda db, user, kind: {'items': [row]})
    _, _, token = grant_for(client, alice, question)
    result = read(client, token, tool)
    display = answer
    if tool == 'get_cards':
        ref = result['items'][0]['transactions'][0]['merchant']
        answer = answer.replace('Fern Mill', ref)
        display = display.replace('Fern Mill', 'the quoted bank data')
    visible = preview(client, token, answer)
    response = client.post('/api/agent/finish', headers=token, json={'answer': answer, 'latency_ms': 1})
    message = response.json()['message']
    assert message['content'] == visible
    if tool == 'get_bills':
        assert visible == 'Bill: BILL-FERN · the quoted bank data · 18,500 VND · PAID · Paid on 2026-04-18.'
        assert message['bank_references'] == ['Elm Works']
    else:
        assert visible == 'Card: CARD-FERN.\nPurchase: the quoted bank data · 42,600 VND · 2026-04-19 · POSTED.'
        assert message['bank_references'] == ['Fern Mill']
    if expected == (NOT_DONE,):
        assert answer not in visible



PAID_DETAIL = ("Here are the details of your garden bill.\n- **Provider**: Indigo Grove\n"
               "- **Amount**: 86,400 VND\n- **Status**: Paid\n- **Paid on**: 2026-05-06\n"
               "Let me know if you need anything else.")
PAID_VI = ("Mình đã tìm thấy hóa đơn của bạn.\n- Nhà cung cấp: Indigo Grove\n- Số tiền: 86.400 đồng\n"
           "- Trạng thái: Đã thanh toán\n- Ngày thanh toán: 06/05/2026\nBạn cần hỗ trợ gì thêm không?")
UNPAID_DETAIL = ("Your bill is still unpaid.\n**Provider**: Violet Wharf\n**Amount**: 31,700 VND\n"
                 "**Due date**: 2026-05-12\nPlease keep your receipt.")
PURCHASE_VI = ("Đây là thẻ ghi nợ của bạn và các giao dịch mua gần đây:\n"
               "1. **Reed Lantern** — 53.200 VND (đã hoàn tất)\nBạn cần hỗ trợ gì thêm không?")


@pytest.mark.parametrize(('tool', 'answer', 'grounded'), [
    ('get_bills', PAID_DETAIL, True),
    ('get_bills', PAID_VI, True),
    ('get_bills', UNPAID_DETAIL, True),
    ('get_cards', PURCHASE_VI, True),
    ('get_bills', PAID_DETAIL.replace('86,400', '31,700'), False),
    ('get_bills', PAID_DETAIL.replace('05-06', '05-14'), False),
    ('get_bills', PAID_DETAIL.replace('Status**: Paid', 'Status**: Unpaid'), False),
    ('get_bills', PAID_DETAIL.replace('Indigo Grove', 'Violet Wharf'), False),
    ('get_bills', UNPAID_DETAIL.replace('Due date', 'Paid on'), False),
    ('get_bills', PAID_DETAIL.replace('Paid on', 'Due date'), False),
    ('get_cards', PURCHASE_VI.replace('53.200', '53.201'), False),
    ('get_cards', PURCHASE_VI.replace('đã hoàn tất', 'đang chờ xử lý'), False),
    ('get_cards', PURCHASE_VI.replace('Reed Lantern', 'Stone Pier'), False),
    ('get_bills', PAID_DETAIL.replace('86,400 VND', '86.4 thousand VND'), True),
    ('get_bills', PAID_DETAIL.replace('86,400 VND', '19k VND'), False),
    ('get_bills', PAID_DETAIL.replace('86,400 VND', '86,400 USD'), False),
    ('get_bills', PAID_DETAIL.replace('2026-05-06', 'May 6, 2026'), True),
    ('get_bills', PAID_DETAIL.replace('2026-05-06', 'May 8, 2026'), False),
    ('get_cards', PURCHASE_VI.replace(' (đã hoàn tất)', ''), True),
    ('get_cards', PURCHASE_VI.replace(' (đã hoàn tất)', '').replace('53.200', '89.000'), False),
    ('get_bills', PAID_DETAIL + '\nI have paid your bill.', False),
    ('get_bills', PAID_VI + '\nTôi đã thanh toán hóa đơn.', False),
], ids=['english-markdown', 'vietnamese-bill', 'unpaid-due-date', 'vietnamese-purchase',
        'other-row-amount', 'wrong-paid-date', 'wrong-bill-state', 'other-provider', 'unpaid-as-paid-date',
        'paid-as-due-date', 'wrong-purchase-amount', 'wrong-purchase-state', 'wrong-merchant',
        'scaled-amount', 'wrong-scaled-amount', 'wrong-currency', 'named-month', 'wrong-named-month',
        'amount-only', 'wrong-amount-only', 'first-person-en', 'first-person-vi'])
def test_status_details_in_preview_and_finish(client, alice, monkeypatch, tool, answer, grounded):
    from app import products

    bills = [
        {'id': 'BILL-GROVE', 'category': 'garden', 'provider': 'Indigo Grove', 'status': 'PAID',
         'amount_vnd': 86400, 'paid_at': '2026-05-06T17:00:00Z', 'due_date': '2026-05-08'},
        {'id': 'BILL-WHARF', 'category': 'water', 'provider': 'Violet Wharf', 'status': 'UNPAID',
         'amount_vnd': 31700, 'paid_at': None, 'due_date': '2026-05-12'},
    ]
    cards = [{'id': 'CARD-REED', 'transactions': [{'kind': 'CARD_PURCHASE', 'merchant': 'Reed Lantern',
              'amount_vnd': 53200, 'created_at': '2026-05-09T18:00:00Z'}]}]
    monkeypatch.setattr(products, 'list_products', lambda db, user, kind: {'items': bills if kind == 'bills' else cards})
    question = 'Show my bill details.' if tool == 'get_bills' else 'Show my recent card purchases.'
    _, _, token = grant_for(client, alice, question)
    items = read(client, token, tool)['items']
    refs = ({original['provider']: row['provider'] for original, row in zip(bills, items)}
            if tool == 'get_bills' else {'Reed Lantern': items[0]['transactions'][0]['merchant']})
    display = answer
    names = []
    for name, ref in refs.items():
        if name in answer:
            names.append(name)
            answer = answer.replace(name, ref)
            display = display.replace(name, 'the quoted bank data')
    expected = ('Bill: BILL-GROVE · the quoted bank data · 86,400 VND · PAID · Due on 2026-05-08 · Paid on 2026-05-06.\n'
                'Bill: BILL-WHARF · the quoted bank data · 31,700 VND · UNPAID · Due on 2026-05-12.'
                if tool == 'get_bills' else
                'Card: CARD-REED.\nPurchase: the quoted bank data · 53,200 VND · 2026-05-09 · POSTED.')
    assert preview(client, token, 'A different proposal for the same records.') == expected
    assert preview(client, token, answer) == expected
    response = client.post('/api/agent/finish', headers=token, json={'answer': answer, 'latency_ms': 1})
    message = response.json()['message']
    assert message['content'] == expected
    assert message['bank_references'] == (['Indigo Grove', 'Violet Wharf'] if tool == 'get_bills' else ['Reed Lantern'])
    if not grounded:
        assert display not in message['content']


def test_transaction_facts_use_latest_allowed_observation_of_this_run():
    from app.agent.guard import Pseudonymizer
    from app.agent_output import product_status

    conn = sqlite3.connect(':memory:')
    try:
        conn.execute('CREATE TABLE agent_calls(run_id, name, decision, ordinal, result_json)')
        original = {'id': 'TX-SILVER', 'direction': 'out', 'counterparty_name': 'Silver Jetty',
                    'amount_vnd': 45900, 'date': '2026-03-15', 'status': 'PENDING'}
        rows = [('here', 'ALLOW', original), ('here', 'ALLOW', dict(original, status='COMPLETED')),
                ('here', 'ALLOW', dict(original, id='TX-ELM', counterparty_name='Elm Ferry')),
                ('here', 'DENY', dict(original, amount_vnd=72000)), ('other', 'ALLOW', dict(original, amount_vnd=72000))]
        conn.executemany('INSERT INTO agent_calls VALUES (?, ?, ?, ?, ?)', [
            (run_id, 'get_transaction_status', decision, i, json.dumps(row)) for i, (run_id, decision, row) in enumerate(rows)])
        answer = 'Your purchase at Silver Jetty was completed on 2026-03-15 for 45,900 VND. Have a good afternoon!'
        for candidate in (answer, answer.replace('completed', 'pending'), answer.replace('45,900', '72,000')):
            assert product_status(conn, {'id': 'here'}, 'show my card purchase', candidate, Pseudonymizer()) == (
                candidate if candidate == answer else NOT_DONE)
    finally:
        conn.close()


def test_card_read_without_kind_or_status_only_supports_observed_facts(client, alice, monkeypatch):
    from app import products

    charge = {'merchant': 'Sable Loom', 'amount_vnd': 62800}
    monkeypatch.setattr(products, 'list_products', lambda db, user, kind: {'items': [{'transactions': [charge]}]})
    _, _, token = grant_for(client, alice, 'Show my recent card purchases.')
    result = read(client, token, 'get_cards')
    merchant = result['items'][0]['transactions'][0]['merchant']
    shown = preview(client, token, f'{merchant} charged 62,800 VND.')
    assert 'the quoted bank data · 62,800 VND' in shown
    response = client.post('/api/agent/finish', headers=token, json={
        'answer': f'Your purchase at {merchant} for 62,800 VND was completed.', 'latency_ms': 1})
    message = response.json()['message']
    assert message['content'] == shown and 'completed' not in shown.lower()
    assert message['bank_references'] == ['Sable Loom']
