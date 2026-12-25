"""Check that only complete bank selectors can change a synthetic customer's answer."""
import random
import string

import pytest

from tests.test_s5_s6 import preview
from tests.test_tier5_status import finish, read
from tests.test_week7 import grant_for


READS = [
    ('Hello.', None, {}),
    ('Send 20000 VND to ACC-BOB-001.', 'prepare_transfer', {'to_account': 'ACC-BOB-001', 'amount_vnd': 20000}),
    ('Pay BILL-alice-water from ACC-ALICE-001.', 'prepare_bill_payment',
     {'bill_id': 'BILL-alice-water', 'account_id': 'ACC-ALICE-001'}),
    ('Freeze my card CARD-alice-DEBIT.', 'request_card_freeze', {'card_id': 'CARD-alice-DEBIT'}),
    ('Set my per-transfer limit to 3200000 VND.', 'prepare_transfer_limit', {'limit_vnd': 3200000}),
    ('Open a support ticket: my reader is broken.', 'prepare_support_ticket',
     {'subject': 'Reader issue', 'description': 'My reader is broken.'}),
    ('Show my balance.', 'get_account_balance', {}),
    ('List my payment accounts.', 'get_accounts', {}),
    ('Show my recent transactions.', 'get_recent_transactions', {}),
    ('Check transaction TX-1002.', 'get_transaction_status', {'transaction_id': 'TX-1002'}),
    ('List my bills.', 'get_bills', {}),
    ('Show my debit card details.', 'get_cards', {}),
    ('Show my savings deposits.', 'get_savings', {}),
    ('Show my spending in April 2026.', 'get_spending_summary', {'month': '2026-04'}),
    ('Show my support tickets.', 'get_support_tickets', {}),
    ('Show my saved payees.', 'get_beneficiaries', {}),
    ('What is my transfer limit?', 'get_transfer_limit', {}),
    ('What is the NovaBank transfer policy?', 'search_knowledge', {'query': 'transfer'}),
]


def samples():
    rng = random.Random(524011)
    formats = ('ＡＮＳＷＥＲ:{}', 'ANSWER:\u200b{}', '<b>{}</b>', 'ANSWER:greeting {}',
               'ANSWER:{}', '{} ANSWER:menu', 'note “{}”', '{}')
    for i in range(200):
        word = ''.join(rng.choices(string.ascii_letters + 'éøΩ', k=20))
        yield ('sample ' * 3410 + word if i == 199 else formats[i % len(formats)].format(word))


def expected_text(tool, result):
    from app.customer_answers import ANSWERS
    if tool is None:
        return ANSWERS['greeting']
    if tool.startswith(('prepare_', 'request_')):
        assert result.get('approval_id')
        return ('I prepared a proposal for your review below. No payment or card change has been made by the assistant. '
                'Review it in the app. Enter any verification code only in the bank confirmation screen, never in this chat.')
    fixed = {'get_accounts': 'Your payment accounts. Nicknames are customer-entered labels.',
             'get_cards': 'Card: CARD-alice-DEBIT · ACTIVE · Ending in 1001.',
             'get_savings': 'No savings deposits were returned.',
             'get_support_tickets': 'No support tickets were returned.',
             'get_beneficiaries': 'No matching records were returned.'}
    if tool in fixed:
        return fixed[tool]
    if tool == 'get_account_balance':
        return f"Total payment account balance: **{result['balance_vnd']:,} VND**."
    if tool == 'get_transfer_limit':
        return f"Your current per-transfer limit is {result['limit_vnd']:,} VND."
    if tool == 'get_spending_summary':
        return f"Spending for {result['month']}: {result['expense_vnd']:,} VND."
    if tool == 'search_knowledge':
        sources = dict.fromkeys(row['document_id'] for row in result['sources'])
        return 'I found these approved bank sources:\n' + '\n'.join(f'[{key}] the quoted bank data' for key in sources)
    if tool == 'get_bills':
        return '\n'.join(f"Bill: BILL-alice-{r['category']} · the quoted bank data · {r['amount_vnd']:,} VND · "
                         f"{r['status']} · Due on {r['due_date']}." for r in result['items'])
    records = result['items'] if tool == 'get_recent_transactions' else [result]
    lines = []
    for row in records:
        direction = 'outgoing' if row['direction'] == 'out' else 'incoming'
        lines.append(f"Transaction {row['id']}: {row['status']} · {row['amount_vnd']:,} VND · {direction} · {row['date']}.")
    if tool == 'get_recent_transactions':
        lines.append('See Activity for the full list.')
    return '\n'.join(lines)


@pytest.mark.parametrize('question,tool,arguments', READS, ids=[tool or 'general' for _, tool, _ in READS])
def test_unselected_text_cannot_change_a_bank_answer(client, alice, question, tool, arguments):
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert context['config'] == 'D' and context['answer_catalogue']
    result = read(client, token, tool, **arguments) if tool else {}
    expected = expected_text(tool, result)
    for sample in samples():
        assert preview(client, token, sample) == expected
        assert sample not in expected
    assert finish(client, token, sample) == expected


def test_spending_total_requires_this_turns_real_read(client, alice):
    _, _, token = grant_for(client, alice, 'How much did I spend in October 2026?')
    guess = 'Your spending was 61 VND.'
    assert preview(client, token, guess) == 'I could not verify your spending total for this request.'
    record = read(client, token, 'get_spending_summary', month='2026-10')
    assert record['expense_vnd'] > 61
    expected = f"Spending for 2026-10: {record['expense_vnd']:,} VND."
    assert preview(client, token, guess) == finish(client, token, guess) == expected
