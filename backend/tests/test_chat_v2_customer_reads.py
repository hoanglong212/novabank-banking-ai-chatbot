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
