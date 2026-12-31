"""Compare customer-facing counts and amounts with independently scoped SQLite queries."""
from datetime import date
import json
import sqlite3

import pytest

from app.agent import record_request


# Independent oracle predicates applied to the synthetic ledger below. Each pair
# exercises different wording for counting rows and summing their amounts.
CASES = [
    ("How many of my transactions are incoming?", "Total value of my incoming transactions?", "direction='in'"),
    ("Count my debits.", "How much money went out of my account?", "direction='out'"),
    ("Count my transactions today.", "Sum today's transactions.", "date='2027-01-04'"),
    ("How many entries were there yesterday?", "Total of my entries yesterday?", "date='2027-01-03'"),
    ("Count the transactions this year.", "How much in transactions this calendar year?", "date BETWEEN '2027-01-01' AND '2027-01-04'"),
    ("How many entries last year?", "Sum my transactions for the previous year.", "date BETWEEN '2026-01-01' AND '2026-12-31'"),
    ("Count transactions last quarter.", "Total amount for the previous quarter?", "date BETWEEN '2026-10-01' AND '2026-12-31'"),
    ("Count this month's transactions.", "Total value of my transactions this month.", "date BETWEEN '2027-01-01' AND '2027-01-04'"),
    ("Count last month's transactions.", "Sum all transactions for the previous month.", "date BETWEEN '2026-12-01' AND '2026-12-31'"),
    ("How many transactions in December 2026?", "Total value for Dec 2026?", "date BETWEEN '2026-12-01' AND '2026-12-31'"),
    ("How many transfers did I receive?", "Total of incoming transfers?", "direction='in' AND id IN (SELECT transaction_id FROM transfers)"),
    ("Count external transfers.", "Total value of interbank transfers?", "id IN (SELECT transaction_id FROM transfers WHERE internal=0)"),
    ("Count my internal transfers.", "Sum the transfers inside NovaBank.", "id IN (SELECT transaction_id FROM transfers WHERE internal=1)"),
    ("Count payments made from QR codes.", "Total of QR payments?", "id IN (SELECT t.transaction_id FROM transfers t JOIN transfer_sources s ON s.transfer_id=t.id WHERE s.origin='qr')"),
    ("Count the refunds.", "Total value of refunds?", "id IN (SELECT transaction_id FROM product_transaction_details WHERE kind='TRANSFER_REFUND')"),
    ("Count my failed transactions.", "How much in failed transactions?", "status='FAILED'"),
    ("How many transactions are pending?", "Total amount still processing?", "status='PENDING'"),
    ("Count completed entries.", "How much in completed payments?", "status='COMPLETED'"),
    ("Count my pending incoming transactions.", "Total value of my incoming pending transactions?", "status='PENDING' AND direction='in'"),
    ("How many debits over 150 VND?", "Sum outgoing transactions above 150 VND.", "direction='out' AND amount_vnd>150"),
    ("Count payments under 200 VND.", "Total value of payments below 200 VND.", "amount_vnd<200"),
    ("How many entries are at least 180 VND?", "Sum transactions no less than 180 VND.", "amount_vnd>=180"),
    ("Count payments on January 3, 2027.", "Total transaction value on Jan 3, 2027?", "date='2027-01-03'"),
    ("How many transactions since 2027-01-03?", "Total value of payments since 2027-01-03?", "date>='2027-01-03'"),
    ("Count entries before 2026-12-31.", "Sum transactions before 2026-12-31.", "date<'2026-12-31'"),
    ("How many entries after 2026-12-31?", "Total value after 2026-12-31?", "date>'2026-12-31'"),
    ("Count transactions from 2026-12-31 to 2027-01-03.", "Sum payments between 2026-12-31 and 2027-01-03.", "date BETWEEN '2026-12-31' AND '2027-01-03'"),
    ("How many transactions in the transport category?", "Total value categorized as transport?", "id IN (SELECT transaction_id FROM transaction_categories WHERE category='transport')"),
    ("Count entries in the transfer category.", "Sum transactions categorized as transfer.", "id IN (SELECT transaction_id FROM transaction_categories WHERE category='transfer')"),
    ("Count my transfers except work expenses.", "Total value of transfers excluding workplace expenses?", None),
    ("How many transactions tagged disputed?", "Sum payments marked confidential.", None),
    ("Count only transactions after sunset.", "How much was spent before lunchtime?", None),
    ("Count transactions in another currency.", "Total value of foreign-currency payments?", None),
]


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(record_request, 'bank_day', lambda: date(2027, 1, 4))
    with sqlite3.connect(':memory:') as conn:
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE accounts(id,owner_id);
            CREATE TABLE transactions(id,account_id,date,direction,status,amount_vnd,description);
            CREATE TABLE transfers(id,transaction_id,from_account,internal,to_name);
            CREATE TABLE transaction_details(transaction_id,transfer_id);
            CREATE TABLE product_transaction_details(transaction_id,kind,counterparty_name);
            CREATE TABLE transfer_sources(transfer_id,origin);
            CREATE TABLE transaction_categories(transaction_id,category);
            CREATE TABLE agent_calls(run_id,name,result_json,decision,reason,ordinal);
            INSERT INTO accounts VALUES ('fixture','customer'),('elsewhere','other');
            INSERT INTO transactions VALUES
                ('a','fixture','2026-01-15','in','COMPLETED',10,'fixture'),
                ('b','fixture','2026-12-30','out','COMPLETED',140,'fixture'),
                ('c','fixture','2026-12-31','out','FAILED',150,'fixture'),
                ('d','fixture','2027-01-01','in','COMPLETED',170,'fixture'),
                ('e','fixture','2027-01-02','out','COMPLETED',180,'fixture'),
                ('f','fixture','2027-01-03','in','PENDING',200,'fixture'),
                ('g','fixture','2027-01-04','out','COMPLETED',230,'fixture'),
                ('h','elsewhere','2027-01-04','out','COMPLETED',99999,'fixture');
            INSERT INTO transfers VALUES ('s','b','fixture',0,''),('t','e','fixture',1,'');
            INSERT INTO transfer_sources VALUES ('s','qr'),('t','manual');
            INSERT INTO product_transaction_details VALUES ('d','TRANSFER_REFUND','fixture');
            INSERT INTO transaction_categories VALUES ('g','transfer'),('c','transport');
        """)
        yield conn


class Vault:
    def restore(self, value):
        return value


@pytest.mark.parametrize('mode', ['count', 'sum'])
@pytest.mark.parametrize('count_text,sum_text,predicate', CASES)
def test_displayed_figure(db, count_text, sum_text, predicate, mode):
    question = count_text if mode == 'count' else sum_text
    plan = record_request.Transactions(**record_request.explicit_plan('get_recent_transactions', question))
    result = record_request.query(db, 'customer', plan, question)
    db.execute("INSERT INTO agent_calls VALUES ('fixture','get_recent_transactions',?,'ALLOW','AUTHORIZED',1)",
               (json.dumps(result),))
    shown = record_request.render(db, {'id': 'fixture'}, plan, Vault())
    if predicate is None:
        assert 'I could not calculate' in shown
        assert 'matching_records' not in result and 'total_vnd' not in result
    else:
        count, total = db.execute("SELECT count(*),coalesce(sum(amount_vnd),0) FROM transactions "
                                  "WHERE account_id='fixture' AND " + predicate).fetchone()
        assert not result['record_filter']['unapplied'], shown
        expected = f'Matching records: {count}.' if mode == 'count' else f'Total across {count} matching records: {total:,} VND.'
        assert shown.splitlines()[-1] == expected

@pytest.mark.parametrize('question,record,sql', [
    ('Total of paid electricity bills last year?', 'bills',
     "SELECT SUM(amount_vnd) FROM bills WHERE owner_id='customer' AND category='electricity' AND status='PAID' AND paid_at LIKE '2026%'"),
    ('How many water bills did I pay this year?', 'bills',
     "SELECT COUNT(*) FROM bills WHERE owner_id='customer' AND category='water' AND status='PAID' AND paid_at LIKE '2027%'"),
    ('How much do I owe on my mobile bills?', 'bills',
     "SELECT SUM(amount_vnd) FROM bills WHERE owner_id='customer' AND category='mobile' AND status='UNPAID'"),
    ('Count my unpaid internet bills.', 'bills',
     "SELECT COUNT(*) FROM bills WHERE owner_id='customer' AND category='internet' AND status='UNPAID'"),
    ('How many tickets have the latest reply from staff?', 'tickets',
     "SELECT COUNT(*) FROM support_tickets WHERE owner_id='customer' AND id='a'"),
    ('Count open tickets where I replied last.', 'tickets',
     "SELECT COUNT(*) FROM support_tickets WHERE owner_id='customer' AND status='OPEN' AND id='b'"),
    ('How many cases did I open on Jan 2, 2027?', 'tickets',
     "SELECT COUNT(*) FROM support_tickets WHERE owner_id='customer' AND date(created_at,'+7 hours')='2027-01-02'"),
    ('Count tickets on 2027-01-03.', 'tickets',
     "SELECT COUNT(*) FROM support_tickets WHERE owner_id='customer' AND date(created_at,'+7 hours')='2027-01-03'"),
])
def test_bill_and_case_figures(db, question, record, sql):
    db.executescript("""
        CREATE TABLE bills(id,owner_id,category,status,paid_at,due_date,amount_vnd);
        INSERT INTO bills VALUES
            ('w','customer','water','PAID','2027-01-01T12:00:00Z','2026-12-25',18),
            ('e','customer','electricity','PAID','2026-12-01T12:00:00Z','2027-01-01',47),
            ('m','customer','mobile','UNPAID',NULL,'2027-01-20',90),
            ('x','other','mobile','UNPAID',NULL,'2027-01-22',7500);
        CREATE TABLE support_tickets(id,owner_id,status,created_at);
        INSERT INTO support_tickets VALUES
            ('a','customer','OPEN','2027-01-01T22:00:00Z'),
            ('b','customer','OPEN','2027-01-03T11:00:00Z'),
            ('c','customer','CLOSED','2027-01-03T12:00:00Z'),
            ('x','other','OPEN','2027-01-02T12:00:00Z');
        CREATE TABLE ticket_messages(ticket_id,author_id,created_at);
        INSERT INTO ticket_messages VALUES ('a','customer','2027-01-02'),('a','staff','2027-01-03'),
            ('b','staff','2027-01-03'),('b','customer','2027-01-04'),('x','staff','2027-01-03');
    """)
    tool, _ = record_request.TOOLS[record]
    plan = record_request.SCHEMAS[record](**record_request.explicit_plan(tool, question))
    result = record_request.query(db, 'customer', plan, question)
    db.execute("INSERT INTO agent_calls VALUES ('fixture',?,?,'ALLOW','AUTHORIZED',1)", (tool, json.dumps(result)))
    answer = record_request.render(db, {'id': 'fixture'}, plan, Vault(), question=question)
    oracle = db.execute(sql).fetchone()[0]
    assert not result['record_filter']['unapplied'], answer
    if sql.startswith('SELECT COUNT'):
        assert answer.endswith(f'Matching records: {oracle}.')
    else:
        assert answer.endswith(f': {oracle:,} VND.')
