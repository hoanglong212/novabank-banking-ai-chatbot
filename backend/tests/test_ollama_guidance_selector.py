"""Only the current question and bank-owned vocabulary reach the isolated selector."""
import asyncio
import json
import logging

import httpx
import pytest

from agent_service import main as service
from app.customer_answers import ANSWERS, DESCRIPTIONS, SELECTOR_TOPICS
from app.dependencies import get_db
from tests.test_week7 import grant_for


SHORTLIST = ['greeting', 'thanks', 'menu', 'goodbye', 'own-records']
PRIVATE_NEED = 'synthetic-need-marker-47d193'


@pytest.mark.parametrize('failure_stage,reply,expected', [
    (0, None, 'thanks'),
    (1, '{"ids":["unknown-topic","thanks","menu","goodbye","own-records"]}', 'menu'),
    (1, 'Some free text', 'menu'),
    (1, '{"ids":', 'menu'),
    (1, 'timeout', 'menu'),
    (1, 'http error', 'menu'),
    (1, '{"ids":[],"text":"untrusted"}', 'menu'),
    (1, '{"ids":"thanks"}', 'menu'),
    (2, '{"need":"reason","id":"unknown-topic"}', 'greeting'),
    (2, '{"need":"reason","id":"thanks","text":"untrusted"}', 'greeting'),
    (2, '{"need":"reason","id":["thanks"]}', 'greeting'),
    (2, '{"id":', 'greeting'),
    (2, 'Unstructured final reply', 'greeting'),
    (2, '{"id":"thanks"}', 'greeting'),
    (2, '{"need":null,"id":"thanks"}', 'greeting'),
    (2, 'timeout', 'greeting'),
    (2, 'http error', 'greeting'),
])
def test_isolated_selector_after_public_search(client, alice, monkeypatch, caplog, failure_stage, reply, expected):
    caplog.set_level(logging.DEBUG)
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
            answer = (json.dumps({'ids': SHORTLIST}) if len(selectors) == 1 else
                      json.dumps({'need': PRIVATE_NEED, 'id': 'thanks'}))
            if len(selectors) == failure_stage:
                if reply == 'timeout':
                    raise httpx.ReadTimeout('synthetic timeout', request=request)
                if reply == 'http error':
                    return httpx.Response(503)
                answer = reply
            return httpx.Response(200, json={'message': {'content': answer}})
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
    assert len(classifiers) == 1 and len(selectors) == (1 if failure_stage == 1 else 2)
    assert len(planners) == (2 if expected == 'menu' else 0)
    assert tools == (['search_knowledge'] if expected == 'menu' else [])
    topics = {**SELECTOR_TOPICS, 'own-records': service.RECORD_DESCRIPTION}
    for selector in selectors:
        assert len(selector['messages']) == 2
        prompt, current = selector['messages']
        assert prompt['role'] == 'system' and current == {'role': 'user', 'content': question}
        assert all(value not in json.dumps(selector) for value in (source, prose, history, PRIVATE_NEED))
        assert selector['model'] == context['model']
        assert selector['options']['num_ctx'] == service.PLANNER_CTX
        assert selector['options']['num_predict'] <= 160 and selector['options']['temperature'] == 0
        assert 'tools' not in selector and selector['stream'] is False
    first = selectors[0]
    assert first['messages'][0]['content'] == (
        'List the five topic ids most likely to answer the customer question, best first. '
        'Choose own-records for an actual lookup or action, a guidance topic for instructions, and menu for general capabilities.\n'
        + '\n'.join(f'{key}: {value}' for key, value in topics.items()))
    assert first['format'] == {'type':'object','required':['ids'],'additionalProperties':False,
                               'properties':{'ids':{'type':'array','items':{'type':'string','enum':list(topics)},
                                                    'minItems':5,'maxItems':5}}}
    if len(selectors) == 2:
        second = selectors[1]
        assert second['messages'][1] == first['messages'][1]
        assert list(second['format']['properties']) == ['need','id']
        assert second['format'] == {'type':'object','required':['need','id'],'additionalProperties':False,
                                    'properties':{'need':{'type':'string'},'id':{'type':'string','enum':SHORTLIST}}}
        assert second['messages'][0]['content'] == (
            'Each line is a topic id and the answer the customer will see. '
            'First write in need, in at most 15 words, what the customer wants to know or do. Then choose the id that gives exactly that. '
            + '\n'.join(f'{key}: {ANSWERS.get(key, service.RECORD_DESCRIPTION)}' for key in SHORTLIST))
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
    assert detail.pop('selector_id', None) == (expected if failure_stage != 1 else None)
    assert detail == {'path': 'selector' if failure_stage != 1 else 'fallback', 'id': expected,
                      'candidates': [] if failure_stage == 1 else SHORTLIST}
    assert PRIVATE_NEED not in ''.join(frames) + json.dumps(saved) + json.dumps(detail) + caplog.text
    assert PRIVATE_NEED not in json.dumps(planners + classifiers + selectors)
    with get_db().connect() as conn:
        audit = conn.execute('SELECT detail_json FROM security_events WHERE run_id=?', (run['run_id'],)).fetchall()
        assert all(PRIVATE_NEED not in row[0] for row in audit)
    if failure_stage == 0:
        # The next turn rebuilds planner history from the saved conversation.
        next_run = client.post('/api/agent/runs', headers=alice, json={
            'conversation_id': cid, 'content': 'Tell me more about savings.', 'profile': 'defended'})
        next_run.raise_for_status()
        next_token = {'Authorization': 'Bearer ' + next_run.json()['delegated_token']}
        next_context = client.get('/api/agent/context', headers=next_token).json()
        assert PRIVATE_NEED not in json.dumps(next_context)
        from tests.agent_acceptance_helpers import exercise
        monkeypatch.setattr(service.httpx, 'AsyncClient', original)
        later, _, _ = exercise(client, monkeypatch, next_token,
                               [{'content': 'Synthetic planner reply.'}], selector_id='menu')
        assert later and PRIVATE_NEED not in json.dumps(later)
        assert PRIVATE_NEED not in caplog.text


@pytest.mark.parametrize('candidates', [['outside-the-catalogue'], ['thanks'] * 6, ['customer supplied free text']])
def test_finish_rejects_untrusted_candidate_trace(client, alice, candidates):
    cid, run, token = grant_for(client, alice, 'Hello.')
    messages_before = client.get(f'/api/conversations/{cid}/messages', headers=alice).json()
    response = client.post('/api/agent/finish', headers=token, json={
        'answer':'', 'selection':'ANSWER:thanks', 'selector_ms':1, 'latency_ms':1, 'candidates':candidates})
    assert response.status_code == 422
    trace = client.get('/api/agent/runs/' + run['run_id'], headers=alice).json()
    assert 'answer_choice' not in trace
    assert client.get(f'/api/conversations/{cid}/messages', headers=alice).json() == messages_before
    with get_db().connect() as conn:
        assert not conn.execute("SELECT 1 FROM security_events WHERE event='answer_chosen' AND run_id=?",
                                (run['run_id'],)).fetchone()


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
