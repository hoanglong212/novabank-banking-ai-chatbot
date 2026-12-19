import sqlite3

import pytest

from app.bill_chat import REVIEW, review_reply


@pytest.fixture
def history():
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE messages(conversation_id, role, content, created_at)')
    conn.executemany('INSERT INTO messages VALUES (?,?,?,?)', [
        ('a', 'user', 'find me all the unpaid bills', 1),
        ('a', 'assistant', 'You have three unpaid bills. Would you like to pay any of these bills now?', 2),
    ])
    yield conn
    conn.close()


@pytest.mark.parametrize('reply', ['yes pay all', 'yes', 'yes do it for me', 'pay them all'])
def test_short_followup_opens_review_only_in_bill_thread(history, reply):
    assert review_reply(history, 'a', reply) == REVIEW
    assert review_reply(history, 'b', reply) is None
    history.execute("INSERT INTO messages VALUES ('a','user','Show my balance',3)")
    assert review_reply(history, 'a', reply) is None


def test_explicit_review_is_read_only(history):
    for text in ('Pay all my unpaid bills', 'Thanh toán tất cả hóa đơn'):
        assert review_reply(history, 'b', text) == REVIEW
    for text in ('Do not pay all bills', 'pay BILL-001', 'pay all except water'):
        assert review_reply(history, 'a', text) is None
    assert history.total_changes == 2
