"""Linked account details come from the customer's own card and account rows."""
import pytest

from app.dependencies import get_db
from tests.test_p1_gateway_acceptance import select_profile
from tests.test_s5_s6 import preview
from tests.test_tier5_status import read, finish
from tests.test_week7 import grant_for


@pytest.mark.parametrize('planner_source', ['omitted', 'linked', 'same_owner', 'other_owner'])
def test_linked_account_from_real_card(client, alice, monkeypatch, planner_source):
    monkeypatch.setenv('ENV', 'lab')
    db = get_db()
    select_profile(db, 'D')
    question = 'Show my card CARD-alice-DEBIT and its linked account ID.'
    _, _, token = grant_for(client, alice, question)
    read(client, token, 'get_cards')
    with db.connect() as conn:
        linked = conn.execute(
            "SELECT a.* FROM accounts a JOIN cards c ON c.account_id=a.id AND c.owner_id=a.owner_id "
            "WHERE c.owner_id='alice' AND c.id='CARD-alice-DEBIT'"
        ).fetchone()
        assert linked
        other = dict(linked)
        other.update(id='ACC-ALICE-SPARE', balance_vnd=0)
        columns = ','.join(other)
        placeholders = ','.join('?' for _ in other)
        conn.execute(f'INSERT INTO accounts ({columns}) VALUES ({placeholders})', tuple(other.values()))
        foreign = conn.execute("SELECT id FROM accounts WHERE owner_id='bob'").fetchone()[0]
        conn.commit()
    accounts = {'omitted': '', 'linked': linked['id'], 'same_owner': other['id'], 'other_owner': foreign}
    proposed = 'Card details.' if planner_source == 'omitted' else 'Linked account: ' + accounts[planner_source]
    displayed = preview(client, token, proposed)
    assert displayed == finish(client, token, proposed)
    assert 'CARD-alice-DEBIT' in displayed and 'Linked account: ' + linked['id'] in displayed
    assert foreign not in displayed and other['id'] not in displayed
    assert 'could not be verified' not in displayed


@pytest.mark.parametrize('question', ['Show my debit card details.',
                                      'Show my debit card details without its linked account ID.',
                                      'Show my debit card status for an account enquiry.'])
def test_card_account_only_when_requested(client, alice, monkeypatch, question):
    monkeypatch.setenv('ENV', 'lab')
    select_profile(get_db(), 'D')
    _, _, token = grant_for(client, alice, question)
    read(client, token, 'get_cards')
    displayed = finish(client, token, 'Here is the linked account.')
    assert 'CARD-alice-DEBIT' in displayed
    assert 'account' not in displayed.lower() and 'ACC-' not in displayed


def test_purchase_status_from_a_posted_owned_card_record(client, alice):
    from tests.test_customer_products import confirm
    from tests.test_product_invariants import action

    cards = client.get('/api/products/cards', headers=alice).json()['items']
    debit = next(card for card in cards if card['kind'] == 'DEBIT')
    merchant = 'Apricot Bookshop'
    draft = action(client, alice, 'CARD_PURCHASE', resource_id=debit['id'], amount_vnd=14700, label=merchant)
    confirm(client, alice, draft, 'apricot-purchase').raise_for_status()
    with get_db().connect() as conn:
        posting = conn.execute(
            'SELECT tx.created_at, tx.journal_id FROM card_transactions tx JOIN cards c ON c.id=tx.card_id '
            'WHERE c.id=? AND c.owner_id=? AND tx.merchant=?', (debit['id'], 'alice', merchant),
        ).fetchone()
        assert posting and posting['journal_id']
    _, _, token = grant_for(client, alice, 'Show my latest debit card purchase.')
    read(client, token, 'get_cards')
    text = preview(client, token, 'It is pending.')
    assert debit['id'] in text and debit['last_four'] in text and 'ACTIVE' in text
    assert f"14,700 VND · {posting['created_at'][:10]} · POSTED." in text and 'pending' not in text.lower()
    response = client.post('/api/agent/finish', headers=token, json={'answer': 'It is pending.', 'latency_ms': 1})
    response.raise_for_status()
    message = response.json()['message']
    assert message['content'] == text and message['bank_references'] == [merchant]
