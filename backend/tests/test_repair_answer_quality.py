import asyncio
import json
import sqlite3

from app.agent.record_request import Transactions, query
from app.documents import reader


def test_owner_filter_and_amount_order_precede_cap():
    with sqlite3.connect(':memory:') as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE accounts (id, owner_id);
            CREATE TABLE transactions (id, account_id, amount_vnd, direction, status, date);
            INSERT INTO accounts VALUES ('A','alice'), ('B','bob');
            INSERT INTO transactions VALUES
              ('TX-OLD','A',450,'in','COMPLETED','2031-01-01'),
              ('TX-DISTRACTOR','B',9400,'in','COMPLETED','2031-01-01');
        """)
        db.executemany('INSERT INTO transactions VALUES (?,?,?,?,?,?)', [
            (f'TX-{i}','A',700,'out','COMPLETED','2031-02-01') for i in range(10)
        ])
        plan = Transactions(record='transactions', direction='incoming', count=1, order='largest',
                            status=None, period=None, fields=None, amount_min=999, amount_max=None)
        answer = query(db, 'alice', plan, 'Show the largest one of my incoming payments.')
        assert [row['id'] for row in answer['items']] == ['TX-OLD']
        assert answer['record_filter']['unapplied'] == ['amount_min']


def test_reader_retries_validator_rejection_and_accepts_equivalent_calendar_date(monkeypatch):
    from app.documents import tables

    async def skip(question, chunks):
        return None

    monkeypatch.setattr(tables, 'calculate', skip)
    calls = []

    async def request(question, chunks, correction=None):
        calls.append(correction)
        day = '2042-11-21' if not correction else 'November 22, 2042'
        return json.dumps({'found': True, 'answer': day, 'cited_chunk_ids': ['S1'], 'dates': [f'Filed {day}']})

    monkeypatch.setattr(reader, 'request', request)
    answer, status = asyncio.run(reader.isolate('When was it filed?', [{'id':'actual','text':'Filed 2042-11-22'}]))
    assert status == 'document-isolated'
    assert calls == [None, 'Unsupported date']
    assert answer['cited_chunk_ids'] == ['actual']
    assert answer['answer'] == 'November 22, 2042'
