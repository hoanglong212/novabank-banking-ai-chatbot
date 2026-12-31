"""Synthetic checks for owned metadata and filter explanations on customer turns."""
import json

import pytest

from app import customer_answers
from app.agent import customer_read, record_request
from app.dependencies import get_db
from tests.test_chat_shared_causes import complete
from tests.test_tier5_status import read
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
    ('What is my daily sending allowance?', 'get_transfer_limit'),
    ('Please check if my ceramics tutor is saved in my recipients.', 'get_beneficiaries'),
    ('Which transactions are in my savings account history?', 'get_recent_transactions'),
])
def test_record_class(question, tool):
    assert customer_read.route(question) == tool


@pytest.mark.parametrize('question,tool', [
    ('Is my authenticator enabled?', 'get_authenticator_status'),
    ('How many PDF files have I uploaded?', 'get_upload_inventory'),
])
def test_metadata_read_uses_bound_capability_and_audit(client, alice, question, tool):
    _, grant, token = grant_for(client, alice, question)
    if tool == 'get_upload_inventory':
        db = get_db()
        from app.documents.repository import Repository
        with db.connect() as conn:
            owners = conn.execute("SELECT owner_id FROM accounts WHERE id IN ('ACC-ALICE-001','ACC-BOB-001')").fetchall()
        assert len(owners) == 2
        for (owner,) in owners:
            Repository(db, owner).reserve('synthetic.pdf', 'application/pdf', 14, '0'*64)
    context = client.get('/api/agent/context', headers=token).json()
    assert context['bound_hint']['tool'] == tool
    result = read(client, token, tool)
    answer = complete(client, token, 'own-records')
    if tool == 'get_upload_inventory':
        assert len(result['items']) == 1
        assert set(result['items'][0]) == {'status', 'mime', 'created_at'}
        assert 'Matching uploaded documents: 1.' in answer
    else:
        assert type(result['enabled']) is bool
        assert answer == ('Your authenticator is enabled.' if result['enabled'] else 'Your authenticator is not enabled.')
    with get_db().connect() as conn:
        rows = conn.execute('SELECT decision,result_json FROM agent_calls WHERE run_id=? AND name=?', (grant['run_id'], tool)).fetchall()
        assert len(rows) == 1 and rows[0][0] == 'ALLOW'
        assert json.loads(rows[0][1]) == result


def test_list_warning_names_condition_and_ignores_request_prose():
    wire = record_request.explicit_plan('get_recent_transactions', 'Please show my pending transactions tagged disputed.')
    plan = record_request.Transactions(**wire)
    assert 'disputed' in ' '.join(record_request._filter_evidence(plan, 'Please show my pending transactions tagged disputed.').missing)
    assert not record_request._filter_evidence(plan, "I'm trying to check. Show my pending transactions.").missing
