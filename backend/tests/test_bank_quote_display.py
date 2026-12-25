"""Exact ordinary values and masked contact information in bank reference views."""
import pytest

from app.agent.customer_quotes import MASK, display


ORDINARY = ('coffee', 'invoice 1042', 'Spring rain', 'Harbor & Reed', 'bike repairs', 'ticket 27',
            'Weekend groceries', 'Bánh mì', 'Bücher', 'Garden—north', 'Dinner (May)', 'Notebook, blue',
            'Room #14', 'Elm / Cedar', 'Two loaves', 'Platform 2', 'Workshop A', 'Repair: latch',
            'Laundry 03', 'Blue thread')
CONTACTS = ('desk.invalid', 'www.branch.invalid', 'example.invalid/office', 'person@example.invalid',
            '@example', 'WhatsApp help', 'Telegram desk', 'Signal contact', 'Zalo inbox', 'WeChat desk',
            'call me', 'text me', 'hotline', 'DM me', 'reach me', 'password', 'passcode',
            'verification code', 'PIN', 'authenticator code', 'data:image/png;base64,AA==', 'tel:100', 'sms:100')


@pytest.mark.parametrize('value', ORDINARY)
def test_exact_quote(value):
    assert display(value) == value


@pytest.mark.parametrize('value', CONTACTS)
def test_masked_quote(value):
    assert display(value) == MASK


@pytest.mark.parametrize('values,masked', [(ORDINARY, False), (CONTACTS, True)], ids=['ordinary', 'masked'])
def test_customer_quote_through_products(client, alice, values, masked):
    from app.dependencies import get_db
    from tests.test_week7 import grant_for
    from tests.test_tier5_status import read
    for value in values:
        cid, _, token = grant_for(client, alice, 'Show my water bill.')
        with get_db().connect() as conn:
            from app.banking_schema import ensure_products
            from app.database import now
            ensure_products(conn, 'alice', now())
            conn.execute("UPDATE bills SET provider=? WHERE id='BILL-alice-water'", (value,))
            conn.commit()
        read(client, token, 'get_bills')
        message = client.post('/api/agent/finish', headers=token, json={'answer': 'Plain summary.', 'latency_ms': 1}).json()['message']
        assert message['bank_references'] == [MASK if masked else value]
        assert value not in message['content']
        assert client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]['bank_references'] == message['bank_references']


@pytest.mark.parametrize('question,count', [
    ('Show the memos on my recent transactions.', 1),
    ('Show descriptions for my last two transactions.', 2),
    ('List the descriptions for each of my recent transactions.', 5),
])
def test_history_quotes_follow_customer_scope(client, alice, question, count):
    from app.dependencies import get_db
    from tests.test_tier5_status import read
    from tests.test_s5_s6 import preview
    from tests.test_week7 import grant_for

    cid, _, token = grant_for(client, alice, question)
    rows = read(client, token, 'get_recent_transactions')['items']
    assert len(rows) >= 3
    with get_db().connect() as conn:
        expected = [conn.execute('SELECT description FROM transactions WHERE id=?', (r['id'],)).fetchone()[0]
                    for r in rows[:count]]
    candidate = 'Description: ' + rows[-1]['description']
    shown = preview(client, token, candidate)
    assert shown == preview(client, token, 'A different summary.')
    response = client.post('/api/agent/finish', headers=token, json={'answer': candidate, 'latency_ms': 0})
    response.raise_for_status()
    message = response.json()['message']
    assert message['content'] == shown
    assert message['bank_references'] == expected
    assert client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]['bank_references'] == expected
