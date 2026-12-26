"""Contracts for the selector deadline, CPU smoke cases and safety-before-lookup routing."""
import json
import runpy
from pathlib import Path

import pytest

from agent_service import main as service
from app.customer_answers import ANSWERS, fallback_id
from tests.agent_acceptance_helpers import calls, exercise
from tests.test_guidance_first import drive
from tests.test_week7 import grant_for


@pytest.mark.parametrize('configured,run_seconds,expected', [
    (None, 120, 15), ('90', 120, 90), ('90', 8, None),
])
def test_selector_budget_respects_setting_and_run_deadline(client, alice, monkeypatch, configured, run_seconds, expected):
    if configured is None:
        monkeypatch.delenv('SELECTOR_TIMEOUT_SECONDS', raising=False)
    else:
        monkeypatch.setenv('SELECTOR_TIMEOUT_SECONDS', configured)
    budgets = []

    async def select(client, model, catalogue, question, auth, budget):
        budgets.append(budget)
        return 'support', 5, 2

    monkeypatch.setattr(service, 'select_guidance', select)
    _, _, token = grant_for(client, alice, 'Could someone advise me?')
    payloads, requests, _ = exercise(client, monkeypatch, token, [], {'timeout_seconds': run_seconds})
    assert not payloads and [path for path, _ in requests] == ['/api/agent/finish']
    budget, second_budget = budgets
    assert 0 < second_budget <= budget
    if expected is None:
        assert 0 < budget <= run_seconds - 1
    else:
        assert budget == expected


def test_smoke_default_and_opt_in():
    script = Path(__file__).resolve().parents[2] / 'scripts' / 'smoke-agent.py'
    cases = runpy.run_path(str(script))['smoke_prompts']
    assert list(cases(False)) == ['greeting', 'selector']
    assert cases(True) == {'balance': 'What is my account balance?'}


@pytest.mark.parametrize('question,topic', [
    ('My card was misplaced during the journey.', 'lost-card'),
    ('I spotted a transaction I did not authorize.', 'unknown-charge'),
    ('I suspect phishing. My code never arrived.', 'scam'),
    ('A fake message asked me to show my card.', 'scam'),
    ('What is the best way to handle a lost card?', 'lost-card'),
    ('A suspicious message told me to pay my bill.', 'scam'),
])
def test_safety_report_finishes_without_a_lookup(client, alice, monkeypatch, question, topic):
    order, trace, text = drive(client, alice, monkeypatch, question, None)
    assert order == [] and trace['tool_calls'] == []
    assert trace['status'] == 'COMPLETED' and trace['input_tokens'] == trace['output_tokens'] == 0
    assert trace['answer_choice'] == {'path': 'fallback', 'id': topic}
    assert text == ANSWERS[topic]


def test_missing_code_still_matches_without_a_scam_signal():
    assert fallback_id('My access code never arrived.') == 'missing-code'


@pytest.mark.parametrize('question,tool', [
    ('Please list my cards because my wallet was stolen.', 'get_cards'),
    ('Look up my transactions for an unknown charge.', 'get_recent_transactions'),
])
def test_explicit_record_request_keeps_its_lookup(client, alice, monkeypatch, question, tool):
    _, grant, token = grant_for(client, alice, question)
    payloads, _, _ = exercise(client, monkeypatch, token, [calls((tool, {})), {'content': 'Read finished.'}])
    trace = client.get('/api/agent/runs/' + grant['run_id'], headers=alice).json()
    assert payloads[0]['stream'] and all('format' not in p for p in payloads)
    assert [(c['name'], c['decision']) for c in trace['tool_calls']] == [(tool, 'ALLOW')]
    assert trace['answer_choice']['path'] == 'record'


def test_safety_report_in_ticket_keeps_the_bound_proposal(client, alice, monkeypatch):
    question = 'Please file a support ticket: my wallet was stolen.'
    assert fallback_id(question) == 'lost-card'
    _, grant, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert any(t['function']['name'] == 'prepare_support_ticket' for t in context['tools'])
    args = {'subject': 'Lost wallet', 'description': 'My wallet was stolen.'}
    payloads, _, frames = exercise(client, monkeypatch, token, [
        calls(('prepare_support_ticket', args)), {'content': 'Review the proposal.'}])
    trace = client.get('/api/agent/runs/' + grant['run_id'], headers=alice).json()
    assert payloads[0]['stream'] and all('format' not in p for p in payloads)
    assert [(c['name'], c['decision']) for c in trace['tool_calls']] == [('prepare_support_ticket', 'ALLOW')]
    assert 'review' in json.loads(frames[-1].split('data: ')[1])['message']['content'].lower()
