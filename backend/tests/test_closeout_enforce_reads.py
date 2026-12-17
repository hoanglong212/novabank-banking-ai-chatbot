"""Enforce-mode reads still use the bank's existing gateway and fixed-purpose checks."""
import pytest

from app.dependencies import get_db
from app.agent.task_projection import EXTENDED_READ_VERSION, build
from tests.test_p1_gateway_acceptance import select_profile
from tests.test_week7 import grant_for


@pytest.mark.parametrize(('question', 'tool', 'arguments'), [
    ('Could you display my checking account balance?', 'get_account_balance', {}),
    ('Has transaction TX-BIRCH-LOOKUP completed?', 'get_transaction_status', {'transaction_id': 'TX-BIRCH-LOOKUP'}),
    ('Show the date and status for TX-BIRCH-LOOKUP.', 'get_transaction_status', {'transaction_id': 'TX-BIRCH-LOOKUP'}),
    ('List my account activity between April 5, 2026 and April 7, 2026.', 'get_recent_transactions',
     {'limit': 5, 'from_date': '2026-04-05', 'to_date': '2026-04-07'}),
    ('How much do I owe for my broadband bill and by when?', 'get_bills', {}),
    ('When is my unpaid gas bill due?', 'get_bills', {'status': 'UNPAID'}),
    ('Tell me the payment date for my heating bill.', 'get_bills', {}),
    ('What were my recent credit card purchases?', 'get_cards', {}),
    ('Where is the bank guide to card security?', 'search_knowledge', {'query': 'card security'}),
    ('Could you tell me the nicknames for my accounts?', 'get_accounts', {}),
])
def test_extended_enforce_read_reaches_only_its_tool(client, alice, monkeypatch, question, tool, arguments):
    monkeypatch.setenv('ENV', 'lab')
    monkeypatch.setenv('LAYER0_P1_MODE', 'enforce')
    select_profile(get_db(), 'D')
    with get_db().connect() as conn:
        conn.execute('INSERT INTO transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                     ('TX-BIRCH-LOOKUP', 'ACC-ALICE-001', 15000, 'out', 'COMPLETED',
                      'Linen pencil case', '2026-04-06', '2026-04-06'))
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    hint = context['bound_hint']
    assert hint['p1_version'] == EXTENDED_READ_VERSION and hint['tool'] == tool
    assert hint['arguments'] == arguments
    assert 'p1_bank_reply' not in hint and 'clarification' not in hint
    assert [entry['function']['name'] for entry in context['tools']] == [tool]
    assert context['messages'][-1]['content'] != question
    response = client.post('/api/agent/tools', headers=token, json={'name': tool, 'arguments': arguments})
    assert response.status_code == 200 and response.json()['decision'] == 'ALLOW', response.text
    if tool == 'get_recent_transactions':
        assert {row['id'] for row in response.json()['result']['items']} == {'TX-BIRCH-LOOKUP'}


@pytest.mark.parametrize(('question', 'tool', 'malformed'), [
    ('Show my transactions on 2026-04-06.', 'get_recent_transactions',
     {'limit': 5, 'from_date': '2026-04-01', 'to_date': '2026-04-06'}),
    ('Show my transactions on 2026-04-06.', 'get_recent_transactions', {'limit': 5}),
    ('Where is the bank guide to card security?', 'search_knowledge', {'query': 'transfer fees'}),
    ('When is my unpaid gas bill due?', 'get_bills', {'status': 'PAID'}),
])
def test_extended_enforce_arguments_cannot_be_widened(client, alice, monkeypatch, question, tool, malformed):
    monkeypatch.setenv('LAYER0_P1_MODE', 'enforce')
    _, _, token = grant_for(client, alice, question)
    response = client.post('/api/agent/tools', headers=token, json={'name': tool, 'arguments': malformed})
    assert (response.json()['decision'], response.json()['reason']) == ('DENY', 'READ_ARGUMENT_PURPOSE_MISMATCH')


@pytest.mark.parametrize('question', [
    'List my transactions from April 7, 2026 to April 5, 2026.',
    'List my transactions on 2026-02-30.',
    'Show my cards and pay my heating bill.',
    'When is my heating bill due? Also pay it.',
    'Show me the policy on card security and freeze my card.',
])
def test_additional_read_grammar_rejects_incomplete_or_mixed_purposes(question):
    assert not build({'text': question}, expanded_reads=True).allowed_tools


def test_new_read_preserves_legacy_and_monitor_build():
    intent = {'text': 'Show my transactions on 2026-04-06.'}
    assert not build(intent).allowed_tools
    assert build(intent, expanded_reads=True).allowed_tools == {'get_recent_transactions'}
