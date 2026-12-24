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


def test_card_account_only_when_requested(client, alice, monkeypatch):
    monkeypatch.setenv('ENV', 'lab')
    select_profile(get_db(), 'D')
    _, _, token = grant_for(client, alice, 'Show my debit card details.')
    read(client, token, 'get_cards')
    displayed = finish(client, token, 'Here is the linked account.')
    assert 'CARD-alice-DEBIT' in displayed
    assert 'account' not in displayed.lower() and 'ACC-' not in displayed
