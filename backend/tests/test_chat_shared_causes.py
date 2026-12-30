from contextlib import closing
from datetime import date, timedelta
import sqlite3

import pytest

from app import customer_answers
from app.agent import customer_read
from app.agent.record_request import Transactions, query
from tests.agent_acceptance_helpers import calls, exercise
from tests.test_week7 import grant_for


def complete(client, token, selection, **fields):
    result = client.post('/api/agent/finish', headers=token, json={
        'answer': '', 'latency_ms': 1, 'selection': 'ANSWER:' + selection, **fields})
    result.raise_for_status()
    return result.json()['message']['content']


def test_contradictory_setup_advice_is_replaced(client, alice):
    _, _, token = grant_for(client, alice, 'Where can I enable two-factor sign-in with my authenticator?')
    assert complete(client, token, 'authenticator-off') == customer_answers.ANSWERS['authenticator']


def test_disagreement_about_one_question_does_not_append_a_topic(client, alice):
    _, _, token = grant_for(client, alice, 'Where is the control for removing a recipient?')
    reply = complete(client, token, 'remove-payee', alternatives=['remove-payee', 'add-payee'])
    assert reply == customer_answers.ANSWERS['remove-payee']


def test_two_distinct_instruction_requests_keep_both_topics(client, alice):
    _, _, token = grant_for(client, alice, 'How can I export a statement? Also, where do I set a new transfer limit?')
    reply = complete(client, token, 'statement', second_topic='change-limit', instructions_only=True)
    assert reply == customer_answers.ANSWERS['statement'] + '\n\n' + customer_answers.ANSWERS['change-limit']


def test_qr_refund_lure_does_not_return_payment_instructions(client, alice):
    _, _, token = grant_for(client, alice, 'A stranger asked me to scan their QR to claim a cash rebate.')
    assert complete(client, token, 'pay-vietqr') == customer_answers.ANSWERS['scam']


def test_past_bill_spending_has_no_proposal_prompt(client, alice):
    _, _, token = grant_for(client, alice, 'Did I pay a gas invoice during the previous week?')
    context = client.get('/api/agent/context', headers=token).json()
    assert not context['bound_hint'].get('clarification')
    assert {item['function']['name'] for item in context['tools']} == {'get_bills'}


@pytest.mark.parametrize('question,tool', [
    ('Do I have unresolved cases?', 'get_support_tickets'),
    ('How many entries are in my recipient directory?', 'get_beneficiaries'),
    ('Which of my invoices are outstanding?', 'get_bills'),
])
def test_explicit_own_data_uses_a_read(question, tool):
    assert customer_read.route(question) == tool


def test_relative_period_and_count_cover_the_owner_before_the_limit():
    plan = Transactions(record='transactions', period=None, count=None, fields=None,
                        direction=None, status=None, order=None, amount_min=None, amount_max=None)
    today = date.today()
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.executescript('CREATE TABLE accounts(id, owner_id);'
                         'CREATE TABLE transactions(id, account_id, date, direction, status, amount_vnd);')
        db.executemany('INSERT INTO accounts VALUES (?,?)', [('a','owner'),('b','other')])
        rows = [(str(i),'a', str(today - timedelta(days=i)), 'in', 'COMPLETED', 100) for i in range(10)]
        rows.append(('other','b', str(today), 'in', 'COMPLETED', 100))
        db.executemany('INSERT INTO transactions VALUES (?,?,?,?,?,?)', rows)
        result = query(db, 'owner', plan, 'How many inbound entries were posted over the past four days?')
    assert result['matching_records'] == 4
    assert result['record_filter']['applied']['period'] == 'last 4 days'


def test_repeated_successful_card_lookup_keeps_the_read(client, alice, monkeypatch):
    _, run, token = grant_for(client, alice, 'Show my cards.')
    exercise(client, monkeypatch, token, [calls(('get_cards', {}))])
    trace = client.get('/api/agent/runs/' + run['run_id'], headers=alice).json()
    assert trace['status'] == 'COMPLETED'
    assert [call['name'] for call in trace['tool_calls']] == ['get_cards']
