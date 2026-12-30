import asyncio
from contextlib import closing
from datetime import date
import sqlite3

import pytest

from agent_service import main as service
from app import customer_answers
from app.agent import customer_read
from app.agent.record_request import Bills, Transactions, date_range, query, supported_filters
from tests.test_week7 import grant_for


@pytest.mark.parametrize('question', [
    'In the app, how should I settle a utility invoice?',
    'Could you explain the steps for a transfer to an outside bank?',
])
def test_payment_instructions_have_no_proposal_or_preflight(client, alice, question):
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert context['selector_question'] and context['guidance_route']
    assert not context['bound_hint'].get('clarification')
    assert not {entry['function']['name'] for entry in context['tools']} & {
        'prepare_transfer', 'prepare_bill_payment'}


def test_card_lifecycle_question_is_an_owned_lookup():
    question = 'Is my credit card still frozen?'
    assert customer_answers.explicit_record_lookup(question)
    assert customer_read.route(question) == 'get_cards'


def test_latest_receipt_uses_one_transaction_and_keeps_receipt_steps():
    question = 'Pull up the newest payment receipt on my account.'
    assert customer_read.route(question) == 'get_recent_transactions'
    plan = Transactions(record='transactions', period=None, count=None, fields=None,
                        direction=None, status=None, order=None, amount_min=None, amount_max=None)
    assert supported_filters(plan, question) == {'order': 'newest', 'count': 1}


def test_compatible_topics_are_shown_together():
    ids = ['transfer-fees', 'view-limit']
    assert customer_answers.matching_guidance(ids) == '\n\n'.join(customer_answers.ANSWERS[key] for key in ids)
    assert customer_answers.matching_guidance(['freeze', 'unfreeze']).startswith(customer_answers.CHOICE_PREFIX)


def test_missing_verifier_result_does_not_confirm_a_safety_guess(monkeypatch):
    async def timed_out(*args, **kwargs):
        return {}

    monkeypatch.setattr(service, 'classify', timed_out)
    result = asyncio.run(service.verify_safety_report(
        None, 'test-model', {}, 'Did my payment finish?', 'unknown-charge', {'unknown-charge': 'Unfamiliar charge'}))
    assert result is None


@pytest.mark.parametrize('period,expected', [
    ('last_7_days', (date(2026, 4, 16), date(2026, 4, 22))),
    ('last_30_days', (date(2026, 3, 24), date(2026, 4, 22))),
    ('last_weekend', (date(2026, 4, 18), date(2026, 4, 19))),
    ('this_week', (date(2026, 4, 20), date(2026, 4, 22))),
    ('this_quarter', (date(2026, 4, 1), date(2026, 4, 22))),
])
def test_calendar_ranges_ending_on_a_wednesday(period, expected):
    assert date_range(period, date(2026, 4, 22)) == expected


def test_owned_bill_total_includes_all_matching_rows_before_limit():
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE bills(id, owner_id, status, due_date, paid_at, category, amount_vnd)')
        db.executemany('INSERT INTO bills VALUES (?,?,?,?,?,?,?)', [
            (str(i), 'sample-owner', 'PAID', '2026-04-22', '2026-04-23', 'water', 100) for i in range(7)
        ] + [('other', 'other-owner', 'PAID', '2026-04-22', '2026-04-23', 'water', 500),
             ('power', 'sample-owner', 'PAID', '2026-04-22', '2026-04-23', 'electricity', 500)])
        plan = Bills(record='bills', period=None, count=2, fields=None, status='paid', order=None,
                     amount_min=None, amount_max=None)
        result = query(db, 'sample-owner', plan, 'Total paid for water bills. Show two results.')
    assert len(result['items']) == 2
    assert result['matching_records'] == 7 and result['total_vnd'] == 700
    assert result['record_filter']['applied']['bill_type'] == 'water'
