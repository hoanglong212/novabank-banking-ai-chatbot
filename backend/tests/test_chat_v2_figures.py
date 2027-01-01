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
    ("How many transfers did I receive?", "Total of incoming transfers?", "direction='in' AND id IN (SELECT transaction_id FROM transfers UNION SELECT transaction_id FROM transaction_details)"),
    ("Count external transfers.", "Total value of interbank transfers?", "id IN (SELECT transaction_id FROM transfers WHERE internal=0 UNION SELECT d.transaction_id FROM transaction_details d JOIN transfers t ON t.id=d.transfer_id WHERE t.internal=0)"),
    ("Count my internal transfers.", "Sum the transfers inside NovaBank.", "id IN (SELECT transaction_id FROM transfers WHERE internal=1 UNION SELECT d.transaction_id FROM transaction_details d JOIN transfers t ON t.id=d.transfer_id WHERE t.internal=1)"),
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
                ('c','fixture','2026-11-30','out','FAILED',150,'fixture'),
                ('d','fixture','2027-01-01','in','COMPLETED',170,'fixture'),
                ('e','fixture','2027-01-02','out','COMPLETED',180,'fixture'),
                ('f','fixture','2027-01-03','in','PENDING',200,'fixture'),
                ('g','fixture','2027-01-04','out','COMPLETED',230,'fixture'),
                ('h','elsewhere','2027-01-04','out','COMPLETED',99999,'fixture'),
                ('dec-out','fixture','2026-12-01','out','COMPLETED',100000,'Clover Press'),
                ('dec-in','fixture','2026-12-02','in','COMPLETED',7000000,'Clover Press'),
                ('dec-ext','fixture','2026-12-03','out','COMPLETED',200000,'Maple Works'),
                ('oth-in','elsewhere','2026-12-01','in','COMPLETED',100000,'Clover Press'),
                ('oth-out','elsewhere','2026-12-02','out','COMPLETED',7000000,'Clover Press'),
                ('oth-ext','elsewhere','2026-12-03','out','COMPLETED',200000,'Islet');
            INSERT INTO transaction_details VALUES ('dec-in','other-sent'),('oth-in','own-sent');
            INSERT INTO transfers VALUES ('own-sent','dec-out','fixture',1,'other'),
                ('other-sent','oth-out','elsewhere',1,'customer'),('ext','dec-ext','fixture',0,'Maple Works'),
                ('else-ext','oth-ext','elsewhere',0,'Islet');
            INSERT INTO transfers VALUES ('s','c','fixture',0,''),('t','e','fixture',1,'');
            INSERT INTO transfer_sources VALUES ('s','qr'),('t','manual');
            INSERT INTO product_transaction_details VALUES ('d','TRANSFER_REFUND','fixture');
            INSERT INTO transaction_categories VALUES ('g','transfer'),('c','transport');
        """)
        yield conn


class Vault:
    def restore(self, value):
        return value


def grouped_oracle(db, predicate, mode):
    lines = []
    for direction, label in [('out', 'Money out'), ('in', 'Money in')]:
        count, total = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(amount_vnd),0) FROM transactions "
            "WHERE account_id='fixture' AND direction=? AND (" + predicate + ")", (direction,)).fetchone()
        value = f'Matching records: {count}.' if mode == 'count' else f'Total across {count} matching records: {total:,} VND.'
        lines.append(f'{label} — {value}')
    return lines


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
        if "direction=" in predicate:
            assert shown.splitlines()[-1] == expected
        else:
            assert shown.splitlines()[-2:] == grouped_oracle(db, predicate, mode)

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


@pytest.mark.parametrize('question,expected', [
    ('How much did I transfer in December?', 'Total across 2 matching records: 300,000 VND.'),
    ('How much did I transfer inside NovaBank in December?', 'Total across 1 matching records: 100,000 VND.'),
    ('How much was I wired in December?', 'Total across 1 matching records: 7,000,000 VND.'),
    ('List transfers that look unusual.', 'I could not filter by "that look unusual".'),
    ('How much were my transfers in December?', 'Money out — Total across 2 matching records: 300,000 VND.\n'
                                                'Money in — Total across 1 matching records: 7,000,000 VND.'),
    ('How much did I spend at night in October?', 'I found no transaction with "night".'),
    ('How much did I spend at home in October?', 'I found no transaction with "home".'),
    ('How much did I spend at Islet?', 'I found no transaction with "islet".'),
    ('Show me December transactions that look odd', 'I could not filter by "that look odd".'),
])
def test_mixed_ledger_customer_answer(db, question, expected):
    plan = record_request.Transactions(**record_request.explicit_plan('get_recent_transactions', question))
    result = record_request.query(db, 'customer', plan, question)
    db.execute("INSERT INTO agent_calls VALUES ('fixture','get_recent_transactions',?,'ALLOW','AUTHORIZED',1)",
               (json.dumps(result),))
    answer = record_request.render(db, {'id':'fixture'}, plan, Vault(), question=question)
    assert expected.casefold() in answer.casefold()
    if 'I found no transaction' in expected:
        assert answer.casefold() == expected.casefold()



# Held out until after the implementation commit d033be7. The oracle declares
# the intended scope here, independently of the production parser.
_DEC = "date BETWEEN '2026-12-01' AND '2026-12-31'"
_INTERNAL = "id IN ('dec-out','dec-in','e')"
_EXTERNAL = "id IN ('dec-ext','c')"


@pytest.mark.parametrize('question,predicate,mode,direction', [
    ('How much have I transferred this year?', "date>='2027-01-01' AND " + _INTERNAL, 'sum', 'out'),
    ('Count completed transfers I sent last month.', _DEC + ' AND ' + _INTERNAL + " OR id='dec-ext'", 'count', 'out'),
    ('How much in incoming internal transfers last month?', _DEC + ' AND ' + _INTERNAL, 'sum', 'in'),
    ('Sum my interbank transfers last month.', _DEC + ' AND ' + _EXTERNAL, 'sum', None),
    ('Count transfers within NovaBank last month.', _DEC + ' AND ' + _INTERNAL, 'count', None),
    ('Total of my completed transfers on December 2, 2026?', "date='2026-12-02'", 'sum', None),
    ('Count incoming transactions above 200000 VND last year.', "amount_vnd>200000 AND date<'2027-01-01'", 'count', 'in'),
    ('How much went out of my account in December 2026?', _DEC, 'sum', 'out'),
    ('How many credits did I receive on December 2?', "date='2026-12-02'", 'count', 'in'),
    ('Total value of my debits on December 1?', "date='2026-12-01'", 'sum', 'out'),
    ('Count transactions from 2026-12-01 through 2026-12-03.', "date BETWEEN '2026-12-01' AND '2026-12-03'", 'count', None),
    ('Sum my completed transactions before December 3.', "status='COMPLETED' AND date<'2026-12-03'", 'sum', None),
    ('Count transactions at Clover Press last month.', _DEC+" AND description='Clover Press'", 'count', None),
    ('Total of incoming transactions at Clover Press in December?', _DEC+" AND description='Clover Press'", 'sum', 'in'),
    ('How much did I spend at Maple Works last year?', "description='Maple Works' AND date<'2027-01-01'", 'sum', 'out'),
    ('Count transactions at Maple Works today.', "description='Maple Works' AND date='2027-01-04'", 'count', None),
    ('How much did I wire last month?', _DEC+" AND id IN ('dec-out','dec-ext','dec-in')", 'sum', 'out'),
    ('How much did I move inside NovaBank last month?', _DEC+' AND '+_INTERNAL, 'sum', 'out'),
    ('Sum transactions on January 1, 2027.', "date='2027-01-01'", 'sum', None),
    ('Count my pending credits over 180 VND.', "status='PENDING' AND amount_vnd>180", 'count', 'in'),
    # Reserved after the parser corrections in 77d53a8.
    ('Count incoming transfers inside NovaBank in December 2026.', _DEC + ' AND ' + _INTERNAL, 'count', 'in'),
    ('How much did we transfer to other banks last month?', _DEC + ' AND ' + _EXTERNAL, 'sum', 'out'),
    ('How many transactions at Maple Works last year?', "description='Maple Works' AND date<'2027-01-01'", 'count', None),
    ('Sum completed debits above 90000 VND.', "status='COMPLETED' AND amount_vnd>90000", 'sum', 'out'),
    ('Count my debits below 160 VND in November.', "date LIKE '2026-11-%' AND amount_vnd<160", 'count', 'out'),
    ('How much in pending credits yesterday?', "date='2027-01-03' AND status='PENDING'", 'sum', 'in'),
    ('Count entries over 100000 VND on December 3.', "date='2026-12-03' AND amount_vnd>100000", 'count', None),
    ('Sum transactions at Clover Press on December 1.', "date='2026-12-01' AND description='Clover Press'", 'sum', None),
    ('Count transactions with Clover Press on December 2.', "date='2026-12-02' AND description='Clover Press'", 'count', None),
    ('Count my completed internal transfers since January 1.', "status='COMPLETED' AND date>='2027-01-01' AND " + _INTERNAL, 'count', None),
    ('Total of failed interbank transfers last year?', "status='FAILED' AND date<'2027-01-01' AND " + _EXTERNAL, 'sum', None),
    ('How much did I send inside NovaBank on December 1?', "date='2026-12-01' AND " + _INTERNAL, 'sum', 'out'),
    ('How many outgoing transfers before December 1?', "date<'2026-12-01' AND (" + _INTERNAL + ' OR ' + _EXTERNAL + ')', 'count', 'out'),
    ('Count credits below 175 VND.', 'amount_vnd<175', 'count', 'in'),
    ('Total of completed payments after December 30?', "date>'2026-12-30' AND status='COMPLETED'", 'sum', None),
    ('Sum payments in the transport category last quarter.', "date LIKE '2026-1_%' AND id='c'", 'sum', None),
    ('How much in refunds this calendar year?', "date>='2027-01-01' AND id='d'", 'sum', None),
    ('How many incoming transactions during December 2026?', _DEC, 'count', 'in'),
    ('Count failed QR payments in November.', "date LIKE '2026-11-%' AND status='FAILED' AND id='c'", 'count', None),
    ('Total of outgoing transactions categorized as transfer?', "id='g'", 'sum', 'out'),
])
def test_held_out_transaction_figures(db, question, predicate, mode, direction):
    plan = record_request.Transactions(**record_request.explicit_plan('get_recent_transactions', question))
    result = record_request.query(db, 'customer', plan, question)
    db.execute("INSERT INTO agent_calls VALUES ('fixture','get_recent_transactions',?,'ALLOW','AUTHORIZED',1)",
               (json.dumps(result),))
    answer = record_request.render(db, {'id':'fixture'}, plan, Vault(), question=question)
    expected = grouped_oracle(db, predicate, mode)
    if direction is None:
        assert answer.splitlines()[-2:] == expected
    else:
        assert answer.splitlines()[-1] == expected[direction == 'in'].split(' — ')[1]


@pytest.mark.parametrize('question,category,status,mode', [
    ('How much is my electricity bill?', 'electricity', None, 'sum'),
    ('Count my electricity invoices.', 'electricity', None, 'count'),
    ('Total of unpaid electricity bills?', 'electricity', 'UNPAID', 'sum'),
    ('How many water invoices have I paid?', 'water', 'PAID', 'count'),
    ('Total value of water bills?', 'water', None, 'sum'),
    ('How many water bills are outstanding?', 'water', 'UNPAID', 'count'),
    ('Sum my paid mobile invoices.', 'mobile', 'PAID', 'sum'),
    ('Count my mobile bills.', 'mobile', None, 'count'),
    ('What is the total of my internet invoices?', 'internet', None, 'sum'),
    ('How many internet bills remain unpaid?', 'internet', 'UNPAID', 'count'),
    ('Sum all my bills.', None, None, 'sum'),
    ('How many paid invoices do I have?', None, 'PAID', 'count'),
    # Additional independent bill questions reserved after the parser changes.
    ('Total value of paid water bills?', 'water', 'PAID', 'sum'),
    ('How many mobile invoices are unpaid?', 'mobile', 'UNPAID', 'count'),
    ('How much in paid electricity invoices?', 'electricity', 'PAID', 'sum'),
    ('Count outstanding electricity bills.', 'electricity', 'UNPAID', 'count'),
    ('Total of my mobile bills?', 'mobile', None, 'sum'),
    ('Count all my paid internet bills.', 'internet', 'PAID', 'count'),
    ('How much do I owe on water invoices?', 'water', 'UNPAID', 'sum'),
    ('How many of my bills are unpaid?', None, 'UNPAID', 'count'),
    ('Count my internet invoices.', 'internet', None, 'count'),
    ('What is the total of paid bills?', None, 'PAID', 'sum'),
    ('How many bills do I have?', None, None, 'count'),
    ('How much in unpaid internet bills?', 'internet', 'UNPAID', 'sum'),
])
def test_held_out_bill_figures(db, question, category, status, mode):
    db.executescript("""
        CREATE TABLE bills(id,owner_id,category,status,paid_at,due_date,amount_vnd);
        INSERT INTO bills VALUES
          ('a','customer','electricity','PAID','2026-12-05','2026-12-08',58000),
          ('b','customer','electricity','UNPAID',NULL,'2027-01-05',61000),
          ('c','customer','water','PAID','2026-12-08','2026-12-08',39000),
          ('d','customer','water','UNPAID',NULL,'2027-01-10',41000),
          ('e','customer','mobile','UNPAID',NULL,'2027-01-29',45000),
          ('f','other','electricity','UNPAID',NULL,'2027-01-12',995000);
    """)
    plan = record_request.Bills(**record_request.explicit_plan('get_bills', question))
    result = record_request.query(db, 'customer', plan, question)
    db.execute("INSERT INTO agent_calls VALUES ('fixture','get_bills',?,'ALLOW','AUTHORIZED',1)", (json.dumps(result),))
    answer = record_request.render(db, {'id':'fixture'}, plan, Vault(), question=question)
    expected = []
    for state in ([status] if status else ['PAID','UNPAID']):
        n, total = db.execute("SELECT count(*),coalesce(sum(amount_vnd),0) FROM bills "
                              "WHERE owner_id='customer' AND status=? AND (? IS NULL OR category=?)",
                              (state, category, category)).fetchone()
        prefix = '' if status else state.capitalize() + ' bills — '
        value = f'Matching records: {n}.' if mode == 'count' else f'Total across {n} matching records: {total:,} VND.'
        expected.append(prefix + value)
    assert answer.splitlines()[-len(expected):] == expected
