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


@pytest.mark.parametrize('question,tool,arguments', READS, ids=[tool or 'general' for _, tool, _ in READS])
def test_unselected_text_cannot_change_a_bank_answer(client, alice, question, tool, arguments):
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert context['config'] == 'D' and context['answer_catalogue']
    if tool:
        read(client, token, tool, **arguments)
    expected = preview(client, token, 'Plain sample wording.')
    for sample in samples():
        assert preview(client, token, sample) == expected
        assert sample not in expected
    assert finish(client, token, sample) == expected
