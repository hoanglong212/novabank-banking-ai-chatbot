"""Customer-scoped evidence for numeric predicates and item-level deposit answers."""
import json

import pytest

from app.agent import customer_read, customer_records, record_request
from tests.test_chat_v2_figures import Vault, db, grouped_oracle  # noqa: F401


def test_original_amount_range_is_inclusive_and_hidden_from_model(db):
    question = 'Count my entries between 140 and 200 VND before January 4, 2027.'
    assert record_request.mask_record_values(question) == 'Count my entries [amount condition] before [date].'
    plan = record_request.Transactions(**record_request.explicit_plan('get_recent_transactions', question))
    result = record_request.query(db, 'customer', plan, question)
    assert not result['record_filter']['unapplied']
    db.execute("INSERT INTO agent_calls VALUES ('fixture','get_recent_transactions',?,'ALLOW','AUTHORIZED',1)",
               (json.dumps(result),))
    answer = record_request.render(db, {'id': 'fixture'}, plan, Vault())
    expected = grouped_oracle(db, "amount_vnd BETWEEN 140 AND 200 AND date < '2027-01-04'", 'count')
    assert answer.splitlines()[-2:] == expected


def test_excluded_status_keeps_other_owners_out(db):
    question = 'Count my entries excluding pending ones.'
    plan = record_request.Transactions(**record_request.explicit_plan('get_recent_transactions', question))
    result = record_request.query(db, 'customer', plan, question)
    assert not result['record_filter']['unapplied']
    db.execute("INSERT INTO agent_calls VALUES ('fixture','get_recent_transactions',?,'ALLOW','AUTHORIZED',1)",
               (json.dumps(result),))
    shown = record_request.render(db, {'id': 'fixture'}, plan, Vault())
    assert shown.splitlines()[-2:] == grouped_oracle(db, "status <> 'PENDING'", 'count')


def test_opened_date_and_principal_come_from_each_screened_deposit():
    rows = [{'id': 'SAV-ABC', 'status': 'ACTIVE', 'opened_at': '2027-01-01T19:10:00+00:00', 'principal_vnd': 150},
            {'id': 'SAV-DEF', 'status': 'ACTIVE', 'opened_at': '2026-12-07', 'principal_vnd': 260}]
    question = 'list the opening date and balance of each deposit'
    answer, verified = customer_records.deposit_details(rows, question, Vault(), {'savings_balance'})
    assert verified
    a, b = answer.splitlines()
    assert 'SAV-ABC' in a and '2027-01-02' in a and '150 VND' in a
    assert 'SAV-DEF' in b and '2026-12-07' in b and '260 VND' in b
    limited, verified = customer_records.deposit_details(rows, 'which deposit opened in december 2026?', Vault(), set())
    assert 'SAV-DEF' in limited and 'SAV-ABC' not in limited and 'VND' not in limited and not verified


def test_saved_recipient_bank_is_a_filter_only_when_named():
    assert customer_read.recipient_bank_predicate('Which payees use Rowan Bank?') == ('named', 'rowan bank')
    assert customer_read.recipient_bank_predicate('List payees at other banks.') == ('external', '')
    assert customer_read.recipient_bank_predicate('Show my saved payees with their bank names.') is None



def test_single_transfer_capacity_question_routes_to_cap():
    assert customer_read.route('How much could we move in a single payment?') == 'get_transfer_limit'


@pytest.mark.parametrize('question,expected_first', [
    ('List my biggest spending in December.', 'dec-ext'),
    ('List my oldest expenses in December.', 'dec-out'),
    ('Show my newest purchases in December.', 'b'),
])
def test_spending_lists_exclude_larger_incoming_transfer(db, question, expected_first):
    # The December fixture contains an incoming transfer of 7,000,000 VND.
    plan = record_request.Transactions(**record_request.explicit_plan('get_recent_transactions', question))
    result = record_request.query(db, 'customer', plan, question)
    assert result['record_filter']['applied']['direction'] == 'outgoing'
    assert not result['record_filter']['unapplied']
    ids = [row['id'] for row in result['items']]
    assert ids[0] == expected_first
    assert set(ids) <= {'dec-out', 'dec-ext', 'b'}


@pytest.mark.parametrize('noun', ['spending', 'expenses', 'purchases'])
def test_spending_total_sums_only_december_outflows(db, noun):
    question = f'Total {noun} in December?'
    plan = record_request.Transactions(**record_request.explicit_plan('get_recent_transactions', question))
    result = record_request.query(db, 'customer', plan, question)
    assert not result['record_filter']['unapplied']
    assert result['matching_records'] == 3 and result['total_vnd'] == 300_140
