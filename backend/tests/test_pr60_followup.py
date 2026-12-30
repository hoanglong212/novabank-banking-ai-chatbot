import json
import sqlite3
from datetime import date

import pytest

from app import customer_answers
from app.agent import customer_read, disclosure, record_request
from tests.test_chat_shared_causes import complete
from tests.test_tier5_status import read
from tests.test_week7 import grant_for


@pytest.fixture
def ledger(monkeypatch):
    monkeypatch.setattr(record_request, 'bank_day', lambda: date(2026, 12, 2))
    with sqlite3.connect(':memory:') as conn:
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE accounts(id,owner_id);
            CREATE TABLE transactions(id,account_id,date,amount_vnd,direction,status,description);
            CREATE TABLE transfers(id,transaction_id,from_account,internal,to_name);
            CREATE TABLE transaction_details(transaction_id,transfer_id);
            CREATE TABLE bills(id,owner_id,due_date,paid_at,amount_vnd,status,category);
            CREATE TABLE cards(id,owner_id,kind);
            CREATE TABLE card_transactions(id,card_id,created_at,amount_vnd,kind,merchant);
            INSERT INTO accounts VALUES ('a','alice'),('b','bob');
            INSERT INTO transactions VALUES
                ('oct','a','2026-10-15',100,'out','COMPLETED',''),
                ('nov','a','2026-11-30',200,'out','COMPLETED',''),
                ('tue','a','2026-12-01',300,'out','COMPLETED',''),
                ('wed','a','2026-12-02',400,'out','COMPLETED',''),
                ('salary','a','2026-12-02',800,'in','COMPLETED',''),
                ('other','b','2026-12-02',9000,'out','COMPLETED','');
            INSERT INTO transfers VALUES
                ('one','oct','a',0,''),('two','nov','a',1,''),('three','tue','a',1,'');
            INSERT INTO bills VALUES
                ('w1','alice','2026-12-05','2026-11-03T12:00:00Z',20,'PAID','water'),
                ('w2','alice','2026-12-06',NULL,30,'UNPAID','water'),
                ('w3','alice','2026-12-01',NULL,25,'UNPAID','water'),
                ('e1','alice','2026-12-06',NULL,50,'UNPAID','electricity'),
                ('i1','alice','2026-12-06',NULL,60,'UNPAID','internet'),
                ('w4','bob','2026-12-06',NULL,1800,'UNPAID','water');
            INSERT INTO cards VALUES ('debit','alice','DEBIT'),('credit','alice','CREDIT'),('foreign','bob','CREDIT');
            INSERT INTO card_transactions VALUES
                ('a','debit','2026-11-26T03:00:00Z',11,'CARD_PURCHASE',''),
                ('b','credit','2026-11-26T03:00:00Z',17,'CARD_PURCHASE',''),
                ('c','foreign','2026-11-26T03:00:00Z',9000,'CARD_PURCHASE',''),
                ('d','credit','2026-11-26T03:00:00Z',9000,'CARD_REFUND','');
        """)
        yield conn


@pytest.mark.parametrize('question, expected', [
    ('How much was my last transfer?', 300),
    ('How much did I pay for water in the last two months?', 20),
    ('How much did I spend yesterday and today?', 700),
    ('How much did I spend in October and November?', 300),
    ('How many transactions did I make on Monday and Tuesday?', 2),
    ('How much do I owe on my water and electricity bills?', 105),
    ('How much did I spend on food last month?', None),
    ('How much did I spend on both my debit and credit cards last week?', 28),
    ('How much did I spend today?', 400),
    ('What is the total of my last 2 transfers?', 500),
    ('What is the total of my last one transfer?', 300),
    ('How much did I spend on Tuesday and Wednesday?', 700),
    ('How much did I spend in November and December?', 900),
    ('How much did I spend in November 2026 and December 2026?', 900),
    ('How much did I spend last week and this week?', 900),
    ('How much did I spend last week versus this week?', None),
    ('How much did I spend in October compared with November?', None),
    ('How much did I spend today without groceries?', None),
    ('How much did I spend last month excluding holidays?', None),
    ('How much did I spend on a hobby yesterday?', None),
    ('How much did I spend on my debit card last week?', 11),
    ('How much did I spend on my credit card last week?', 17),
    ('How much do I owe on my water bills except the overdue ones?', 30),
    ('How much do I owe on my internet and electricity bills?', 110),
    ('How many of my unpaid water bills are there?', 2),
    ('How many of my unpaid and paid water bills are there?', None),
    ('How many of my transactions were completed and pending?', None),
    ('What is the total of my outgoing transfers over 150 VND?', 500),
    ('What is the total of my outgoing transfers over 150 VND or under 120 VND?', None),
    ('How many of my transactions did I make on Tuesday or Wednesday?', 2),
    ('How much did I spend on my grocery or credit card last week?', None),
    ('How much did I spend today minus my spending yesterday?', None),
    ('How much did I spend today and how much did I spend yesterday?', None),
])
def test_figures_require_complete_question(ledger, question, expected):
    tool = customer_read.route(question)
    wire = record_request.explicit_plan(tool, question)
    assert wire is not None
    plan = record_request.SCHEMAS[wire['record']](**wire)
    result = record_request.query(ledger, 'alice', plan, question)
    if expected is None:
        assert result['record_filter']['unapplied']
        assert 'total_vnd' not in result
        assert 'matching_records' not in result
        assert not result['items']
    else:
        assert not result['record_filter']['unapplied']
        assert result.get('total_vnd', result.get('matching_records')) == expected


def test_figures_and_list_notices_render_from_allowed_results(ledger):
    ledger.execute('CREATE TABLE agent_calls(run_id,name,result_json,decision,reason,ordinal)')
    for question, text in (
        ('How much was my last transfer?', 'Total across 1 matching records: 300 VND.'),
        ('How much did I spend on food yesterday?', 'I could not calculate the requested figure. Check Activity.'),
        ('Show my outgoing transactions from today except groceries.', 'Not applied: exclusion requested.'),
    ):
        tool = customer_read.route(question)
        plan = record_request.Transactions(**record_request.explicit_plan(tool, question))
        result = record_request.query(ledger, 'alice', plan, question)
        ledger.execute('INSERT INTO agent_calls VALUES (?, ?, ?, ?, ?, ?)',
                       (question, tool, json.dumps(result), 'ALLOW', 'AUTHORIZED', 1))

        class Vault:
            def restore(self, value):
                return value

        assert text in record_request.render(ledger, {'id': question}, plan, Vault())


def test_model_plan_cannot_discard_requested_filter(ledger):
    plan = record_request.Transactions(
        record='transactions', period='today', count=1, fields=None, direction='incoming',
        status='pending', order=None, amount_min=None, amount_max=None)
    answer = record_request.query(ledger, 'alice', plan, 'How much did I spend on groceries today?')
    assert answer['record_filter']['unapplied']
    assert 'total_vnd' not in answer


def test_unhandled_list_filter_is_reported(ledger):
    wire = record_request.explicit_plan('get_recent_transactions', 'Show my outgoing transactions from today except groceries.')
    plan = record_request.Transactions(**wire)
    result = record_request.query(ledger, 'alice', plan, 'Show my outgoing transactions from today except groceries.')
    assert result['record_filter']['unapplied']
    assert [row['id'] for row in result['items']] == ['wed']


@pytest.mark.parametrize('question', [
    'Can you explain how to pay a water bill?',
    'Tell me how to pay a water bill.',
    'What are the steps to pay an electricity bill?',
    'Show me how to pay a broadband invoice.',
    'I need help paying a water bill.',
    'What is the best way to settle an electricity bill?',
])
def test_payment_instructions_are_not_lookups(client, alice, question):
    assert customer_read.route(question) is None
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert not context['bound_hint'].get('clarification')
    assert complete(client, token, 'own-records') == customer_answers.ANSWERS['pay-bill']


@pytest.mark.parametrize('question', [
    'How much credit do I have left to spend on my credit card?',
    'How much can I still spend on my card?',
])
def test_credit_remaining_is_not_purchase_history(client, alice, question):
    assert customer_read.route(question) == 'get_cards'
    assert disclosure.financial_read_tool({'text': question}) == 'get_cards'
    assert disclosure.financial_classes({'text': question}) == {'card_available'}
    assert record_request.explicit_plan('get_cards', question) is None
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert context['bound_hint']['tool'] == 'get_cards'
    data = read(client, token, 'get_cards')
    credit = sum(item['available_credit_vnd'] for item in data['items'] if item['kind'] == 'CREDIT')
    assert complete(client, token, 'own-records') == f'Available credit on your cards: **{credit:,} VND**.'



@pytest.mark.parametrize('question', [
    'The QR code looks like it has been tampered with. How do I scan it?',
    'A stranger sent me a QR code. Can I upload it to pay?',
    'Someone I do not know sent a payment QR code. How do I use it?',
])
def test_tampered_or_stranger_qr_only_shows_safety(client, alice, question):
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert context['bound_hint']['safety_guidance'] == 'scam'
    assert complete(client, token, 'pay-vietqr', safety_topics=['clicked-link']) == customer_answers.ANSWERS['scam']
