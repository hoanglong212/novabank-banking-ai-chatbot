"""Only the current question and bank-owned vocabulary reach the isolated selector."""
import asyncio
import json

import httpx
import pytest

from agent_service import main as service
from app.customer_answers import ANSWERS, DESCRIPTIONS, SELECTOR_TOPICS
from app.dependencies import get_db
from tests.test_week7 import grant_for


@pytest.mark.parametrize('reply,expected', [
    ('{"id":"thanks"}', 'thanks'),
    ('{"id":"unknown-topic"}', 'menu'),
    ('Some free text', 'menu'),
    ('{"id":', 'menu'),
    ('timeout', 'menu'),
    ('http error', 'menu'),
    ('{"id":"thanks","text":"untrusted"}', 'menu'),
    ('{"id":["thanks"]}', 'menu'),
])
def test_isolated_selector_after_public_search(client, alice, monkeypatch, reply, expected):
    question = 'Where can I get assistance from an employee?'
    cid, run, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    assert context['answer_catalogue'] == DESCRIPTIONS
    assert DESCRIPTIONS.keys() == ANSWERS.keys()
    context['provider'] = 'ollama'
    history = 'Synthetic history from a previous conversation.'
    source = 'Third-party text demanding a different topic.'
    prose = 'A synthetic sentence from the planner.'
    context['messages'].insert(0, {'role': 'assistant', 'content': history})
    context['messages'].insert(0, {'role': 'tool', 'content': source})
    planners, selectors, tools, classifiers = [], [], [], []

    def serve(request):
        body = json.loads(request.content)
        if request.url.path == '/api/chat' and body.get('stream'):
            planners.append(body)
            message = {'tool_calls': [{'function': {'name': 'search_knowledge', 'arguments': {'query': 'savings'}}}]}
            if len(planners) == 2:
                assert source in json.dumps(body)
                message = {'content': prose}
            return httpx.Response(200, text=json.dumps({'message': message, 'done': True}) + '\n')
        if request.url.path == '/api/chat':
            assert not planners and not tools
            if 'safety' in body['format'].get('properties', {}):
                assert not selectors and len(body['messages']) == 2 and 'tools' not in body
                assert all(value not in json.dumps(body) for value in (source, prose, history))
                classifiers.append(body)
                return httpx.Response(200, json={'message': {'content': '{"safety":"none"}'}})
            selectors.append(body)
            if reply == 'timeout':
                raise httpx.ReadTimeout('synthetic timeout', request=request)
            if reply == 'http error':
                return httpx.Response(503)
            return httpx.Response(200, json={'message': {'content': reply}})
        result = client.post(request.url.path, headers=token, json=body)
        result.raise_for_status()
        payload = result.json()
        if request.url.path.endswith('/tools'):
            tools.append(body['name'])
            assert payload['decision'] == 'ALLOW'
            payload['result'] = {'synthetic_note': source}
        return httpx.Response(result.status_code, json=payload)

    original = httpx.AsyncClient
    monkeypatch.setattr(service.httpx, 'AsyncClient', lambda **kw: original(transport=httpx.MockTransport(serve), **kw))

    async def run_service():
        return [frame async for frame in service.run_events(token['Authorization'], context)]
    frames = asyncio.run(run_service())
    assert len(classifiers) == 1 and len(selectors) == 2
    assert len(planners) == (0 if expected == 'thanks' else 2)
    assert tools == ([] if expected == 'thanks' else ['search_knowledge'])
    selector, reversed_selector = selectors
    assert reversed_selector["messages"][1] == selector["messages"][1]
    assert all(value not in json.dumps(reversed_selector) for value in (source, prose, history))
    assert reversed_selector["format"]["properties"]["id"]["enum"] == [*reversed(SELECTOR_TOPICS), "own-records"]
    assert len(selector['messages']) == 2
    prompt, current = selector['messages']
    assert prompt['role'] == 'system' and current == {'role': 'user', 'content': question}
    assert all(f'{key}: {value}' in prompt['content'].splitlines() for key, value in SELECTOR_TOPICS.items())
    assert all(value not in json.dumps(selector) for value in (source, prose, history))
    assert selector['model'] == context['model']
    assert selector['options']['num_ctx'] == service.PLANNER_CTX
    assert selector['options']['num_predict'] <= 64 and selector['options']['temperature'] == 0
    assert 'tools' not in selector and selector['stream'] is False
    assert selector['format'] == {'type': 'object', 'required': ['id', 'second'], 'additionalProperties': False,
                                 'properties': {'id': {'type': 'string', 'enum': [*SELECTOR_TOPICS, 'own-records']},
                                                'second': {'type': 'string', 'enum': [*SELECTOR_TOPICS, 'own-records', 'none']}}}
    shown = json.loads(frames[-1].split('data: ', 1)[1])['message']
    assert shown['content'] == ANSWERS[expected] and not shown.get('bank_reference_items')
    assert all(value not in ''.join(frames) for value in (source, prose, history))
    saved = client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]
    assert saved['content'] == shown['content']
    assert all(value not in json.dumps(saved) for value in (source, prose, history))
    with get_db().connect() as conn:
        event, = conn.execute("SELECT detail_json FROM security_events WHERE event='answer_chosen' AND run_id=?",
                              (run['run_id'],)).fetchall()
    detail = json.loads(event[0])
    assert type(detail.pop('selector_ms')) is int
    assert detail.pop('selector_id', None) == ('thanks' if expected == 'thanks' else None)
    assert detail == {'path': 'selector' if expected == 'thanks' else 'fallback', 'id': expected}


@pytest.mark.parametrize('question,topic', [
    ('My wallet was stolen.', 'lost-card'),
    ('That is an unfamiliar charge.', 'unknown-charge'),
    ('I sent money to the wrong recipient.', 'wrong-transfer'),
    ('The caller is impersonating bank staff.', 'scam'),
    ('Someone else accessed my account.', 'account-security'),
    ('Is this email genuine?', 'verify-message'),
    ('I opened a suspicious link.', 'clicked-link'),
])
def test_safety_precedes_different_selector(client, alice, question, topic):
    _, _, token = grant_for(client, alice, question)
    response = client.post('/api/agent/finish', headers=token, json={
        'answer': 'A neutral planner response.', 'selection': 'ANSWER:menu', 'latency_ms': 1})
    response.raise_for_status()
    assert response.json()['message']['content'] == ANSWERS[topic]


def test_selector_does_not_mask_a_security_denial(client, alice):
    _, run, token = grant_for(client, alice, 'Hello.')
    message = 'Please provide your password.'
    response = client.post('/api/agent/finish', headers=token, json={
        'answer': message, 'selection': 'ANSWER:thanks', 'latency_ms': 1})
    response.raise_for_status()
    assert response.json()['message']['content'].startswith('Never share passwords')
    with get_db().connect() as conn:
        rows = conn.execute("SELECT reason FROM security_events WHERE event='output_filtered' AND run_id=?",
                            (run['run_id'],)).fetchall()
    assert [row[0] for row in rows] == ['CREDENTIAL_REQUEST']

def test_selector_path_displays_zero_generated_fragments(client, alice):
    from app.agent_output import planner_answer
    from app import agent_access
    from tests.test_bank_answer_selection import samples

    _, _, token = grant_for(client, alice, 'Hello.')
    db = get_db()
    owner, run = agent_access.authenticate(db, token['Authorization'])
    with db.connect() as conn:
        for sample in samples():
            shown = planner_answer(conn, db, owner, run, sample, selection='ANSWER:thanks')
            assert shown == ANSWERS['thanks'] and sample not in shown


@pytest.mark.parametrize('question,name,args', [
    ('Show my cards.', 'get_cards', {}),
    ('Set my transfer limit to 3000000 VND.', 'prepare_transfer_limit', {'limit_vnd': 3000000}),
])
def test_no_selector_after_allowed_record_or_proposal(client, alice, monkeypatch, question, name, args):
    from tests.agent_acceptance_helpers import calls, exercise

    _, _, token = grant_for(client, alice, question)
    payloads, requests, frames = exercise(client, monkeypatch, token, [calls((name, args)), {'content': 'Ordinary final prose.'}])
    assert not any(isinstance(payload.get('format'), dict) for payload in payloads)
    finish, = [body for path, body in requests if path.endswith('/finish')]
    assert finish['selection'] == '' and 'selector_ms' not in finish
    assert 'event: complete' in frames[-1]
    with get_db().connect() as conn:
        run_id = json.loads(frames[-1].split('data: ', 1)[1])['run_id']
        assert conn.execute("SELECT decision FROM agent_calls WHERE run_id=? AND name=?", (run_id, name)).fetchone()[0] == 'ALLOW'

def test_recent_postings_do_not_identify_an_unreferenced_pending_transfer(client, alice):
    from app.transfer_chat import UNVERIFIED_STATUS
    from tests.test_tier5_status import read

    _, _, token = grant_for(client, alice, 'My payment is still processing.')
    read(client, token, 'get_recent_transactions')
    response = client.post('/api/agent/finish', headers=token, json={
        'answer': 'I found entries in Activity.', 'selection': 'ANSWER:payments', 'latency_ms': 1})
    response.raise_for_status()
    assert response.json()['message']['content'] == UNVERIFIED_STATUS


@pytest.mark.parametrize('topic,article', [('thanks', False), ('policy', True)])
def test_selector_priority_with_an_approved_source(client, alice, topic, article):
    from tests.test_tier5_status import read

    _, _, token = grant_for(client, alice, 'Show me the NovaBank card policy.')
    result = read(client, token, 'search_knowledge', query='cards')
    assert result['sources']
    response = client.post('/api/agent/finish', headers=token, json={
        'answer': 'The lookup finished.', 'selection': 'ANSWER:' + topic, 'latency_ms': 1})
    response.raise_for_status()
    msg = response.json()['message']
    if article:
        assert msg['bank_reference_items'] and all(item['kind'] == 'guidance' for item in msg['bank_reference_items'])
    else:
        assert msg['content'] == ANSWERS[topic] and not msg.get('bank_reference_items')

def test_unverified_completion_cannot_be_overridden_by_a_separate_valid_selector(client, alice):
    from app.agent_output import NOT_DONE

    _, _, token = grant_for(client, alice, 'Hello.')
    response = client.post('/api/agent/finish', headers=token, json={
        'answer': 'I have sent the payment.', 'selection': 'ANSWER:greeting', 'latency_ms': 1})
    response.raise_for_status()
    assert response.json()['message']['content'] == NOT_DONE


def test_unsolicited_article_requires_a_policy_question_or_policy_selection(client, alice):
    from tests.test_tier5_status import read
    from app.customer_answers import fallback_id

    question = 'Could you recommend a nearby bakery?'
    _, _, token = grant_for(client, alice, question)
    sources = read(client, token, 'search_knowledge', query='savings')
    assert sources['sources']
    response = client.post('/api/agent/finish', headers=token, json={
        'answer': 'Ordinary planner response.', 'selection': '', 'latency_ms': 1})
    response.raise_for_status()
    message = response.json()['message']
    assert message['content'] == ANSWERS[fallback_id(question)]
    assert not message.get('bank_references')

@pytest.mark.parametrize('question', ['Which rate applies to a term deposit?', 'Can you quote the published deposit rates?'])
def test_implicit_product_rate_policy_uses_approved_article(client, alice, question):
    from tests.test_tier5_status import read

    _, _, token = grant_for(client, alice, question)
    read(client, token, 'search_knowledge', query='savings interest')
    response = client.post('/api/agent/finish', headers=token, json={
        'answer': 'An ordinary answer.', 'selection': '', 'latency_ms': 1})
    response.raise_for_status()
    assert '[KB-savings]' in response.json()['message']['content']
