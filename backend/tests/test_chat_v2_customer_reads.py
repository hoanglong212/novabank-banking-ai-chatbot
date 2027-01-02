"""Synthetic checks for owned metadata and filter explanations on customer turns."""
import pytest

from app import customer_answers
from app.agent import customer_read, record_request
from tests.test_chat_shared_causes import complete
from tests.test_week7 import grant_for


def test_catalogue_has_no_hidden_answers():
    active = set(customer_answers.SELECTOR_TOPICS)
    aliases = customer_answers.REPLACED_TOPICS
    assert active == customer_answers.ANSWERS.keys() - aliases.keys()
    assert all(customer_answers.ANSWERS[old] == customer_answers.ANSWERS[new]
               for old, new in aliases.items())


@pytest.mark.parametrize('question,tool', [
    ('What is my current credit card limit?', 'get_cards'),
    ('How much is my total savings balance?', 'get_savings'),
    ('Could you tell me my remaining sending alowance?', 'get_transfer_limit'),
    ('What is my daily sending allowance?', 'get_transfer_limit'),
    ('Please check if my ceramics tutor is saved in my recipients.', 'get_beneficiaries'),
    ("I have a query about the bus fare. May I view yesterday's transactions?", 'get_recent_transactions'),
    ('Which transactions are in my savings account history?', 'get_recent_transactions'),
])
def test_record_class(question, tool):
    assert customer_read.route(question) == tool


@pytest.mark.parametrize('question,topic', [
    ('Is my authenticator enabled?', 'authenticator-status'),
    ('How many PDF files have I uploaded?', 'upload-list'),
    ('When did I last change my transaction PIN?', 'pin-updated-date'),
])
def test_unavailable_profile_field_has_specific_screen(client, alice, question, topic):
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert context['guidance_route']['immediate'] == topic
    assert complete(client, token, topic) == customer_answers.ANSWERS[topic]


def test_list_warning_names_condition_and_ignores_request_prose():
    wire = record_request.explicit_plan('get_recent_transactions', 'Please show my pending transactions tagged disputed.')
    plan = record_request.Transactions(**wire)
    assert 'disputed' in ' '.join(record_request._filter_evidence(plan, 'Please show my pending transactions tagged disputed.').missing)
    assert not record_request._filter_evidence(plan, "I'm trying to check. Show my pending transactions.").missing

@pytest.mark.parametrize('question,missing', [
    ('For our notes, how many incoming transactions were there yesterday?', False),
    ('I was wondering whether you could tell me how much came in yesterday.', False),
    ("I'm balancing my books. What is the total of my outgoing transfers?", False),
    ('For our notes about disputed deposits, how much came in yesterday?', True),
    ('I wanted to know how many disputed transactions posted yesterday.', True),
])
def test_request_introduction_does_not_change_aggregate_scope(question, missing):
    plan = record_request.Transactions(**record_request.explicit_plan('get_recent_transactions', question))
    assert bool(record_request._filter_evidence(plan, question).missing) is missing


def test_feature_questions_and_specific_record_timing():
    from app.customer_answers import requests_instructions

    for question in (
        'How long do bill payments take to settle?',
        'What happens to an invoice when I settle it?',
        'What information would we need to add a recipient?',
        'Will pausing a card stop my payments?',
        'Where on the website can we find our receipts?',
    ):
        assert requests_instructions(question), question
    for question in (
        'How long did my last payment take?',
        'How long does this transfer take?',
        'Show yesterday’s transfers.',
    ):
        assert not requests_instructions(question), question
