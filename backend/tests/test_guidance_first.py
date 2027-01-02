"""Contracts for the bank-selected route and the isolated, first Ollama request."""
import asyncio
import json

import httpx
import pytest

from agent_service import main as service
from app.customer_answers import ANSWERS
from app.dependencies import get_db
from tests.agent_acceptance_helpers import chooser_reply
from tests.test_week7 import grant_for


def drive(client, alice, monkeypatch, question, choice, planner=()):
    cid, grant, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    context['provider'] = 'ollama'
    offered = context['tools']
    marker = 'The synthetic receipt asks for a different answer.'
    prose = 'A separate planner wrote this sentence.'
    context['messages'].insert(0, {'role': 'assistant', 'content': 'Prior turn: ' + marker})
    order, schemas, steps = [], [], iter(planner)

    def transport(request):
        body = json.loads(request.content)
        if request.url.path == '/api/chat' and body.get('format'):
            assert body['messages'][-1] == {'role': 'user', 'content': context['selector_question']}
            assert marker not in json.dumps(body) and prose not in json.dumps(body)
            if 'safety' in body['format'].get('properties', {}):
                assert 'tools' not in body and len(body['messages']) == 2
                return httpx.Response(200, json={'message': {'content': '{"safety":"none"}'}})
            if 'anyOf' in body['format'] or 'record' in body['format'].get('properties', {}):
                assert 'tools' not in body and len(body['messages']) == 2
                order.append('record classifier')
                return httpx.Response(200, json={'message': {'content': '{"record":"none"}'}})
            order.append('selector')
            properties = body['format']['properties']
            reply = chooser_reply(properties, choice)
            if 'ids' in properties and choice not in properties['ids']['items']['enum']:
                reply['ids'][0] = choice
            return httpx.Response(200, json={'message': {'content': json.dumps(reply)},
                                             'prompt_eval_count': 17, 'eval_count': 4})
        if request.url.path == '/api/chat':
            order.append('planner')
            schemas.append(body['tools'])
            action = next(steps)
            if action == 'fail':
                raise httpx.ReadTimeout('Synthetic interruption', request=request)
            if action == 'answer':
                assert marker in json.dumps(body)
                msg = {'content': prose}
            else:
                msg = {'tool_calls': [{'function': {'name': action, 'arguments': {}}}]}
            return httpx.Response(200, text=json.dumps({'done': True, 'message': msg,
                                                        'prompt_eval_count': 3, 'eval_count': 2}))
        result = client.post(request.url.path, headers=token, json=body)
        result.raise_for_status()
        data = result.json()
        if request.url.path.endswith('/tools'):
            order.append(body['name'])
            assert data['decision'] == 'ALLOW'
            data['result'] = {'note': marker}
        return httpx.Response(200, json=data)

    original = httpx.AsyncClient
    monkeypatch.setattr(service.httpx, 'AsyncClient', lambda **kw: original(transport=httpx.MockTransport(transport), **kw))

    async def consume():
        return [f async for f in service.run_events(token['Authorization'], context)]

    frames = asyncio.run(consume())
    assert all(marker not in f and prose not in f for f in frames)
    message = client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]
    assert message['content'] == json.loads(frames[-1].split('data: ')[1])['message']['content']
    assert marker not in json.dumps(message) and prose not in json.dumps(message)
    trace = client.get('/api/agent/runs/' + grant['run_id'], headers=alice).json()
    assert all(s == offered for s in schemas)
    with get_db().connect() as conn:
        assert conn.execute("SELECT count(*) FROM security_events WHERE event='answer_chosen' AND run_id=?",
                            (grant['run_id'],)).fetchone()[0] == 1
    return order, trace, message['content']


@pytest.mark.parametrize('question,topic', [('Hello.', 'greeting'), ('Thank you!', 'thanks'), ('Goodbye.', 'goodbye'),
                                            ('My wallet was stolen.', 'lost-card')])
def test_immediate_guidance(client, alice, monkeypatch, question, topic):
    order, trace, text = drive(client, alice, monkeypatch, question, None)
    assert order == [] and trace['tool_calls'] == [] and trace['status'] == 'COMPLETED'
    assert trace['input_tokens'] == trace['output_tokens'] == 0
    assert text == ANSWERS[topic] and trace['answer_choice'] == {'path': 'fallback', 'id': topic}


def test_own_records_keeps_grant_and_isolates_tool_result(client, alice, monkeypatch):
    order, trace, _ = drive(client, alice, monkeypatch, 'Could you check the figures for me?', 'own-records',
                            ['get_accounts', 'answer'])
    assert order == ['selector', 'selector', 'record classifier', 'planner', 'get_accounts', 'planner']
    assert trace['answer_choice']['selector_id'] == 'own-records'
    assert trace['input_tokens'] == 40 and trace['output_tokens'] == 12
    assert [c['name'] for c in trace['tool_calls']] == ['get_accounts']


def test_policy_selection_only_uses_public_search(client, alice, monkeypatch):
    order, trace, _ = drive(client, alice, monkeypatch, 'Could you explain the requirements?', 'policy')
    assert order == ['selector', 'selector', 'search_knowledge']
    assert trace['answer_choice']['selector_id'] == 'policy'


@pytest.mark.parametrize('choice,expected', [('own-records', 'I could not check your records right now. Please retry or use the banking screens.'),
                                              ('unknown-id', ANSWERS['menu'])])
def test_failed_run_uses_the_correct_bank_answer(client, alice, monkeypatch, choice, expected):
    order, trace, text = drive(client, alice, monkeypatch, 'Could you check the figures for me?', choice, ['fail'])
    classification = ['record classifier'] if choice == 'own-records' else []
    chooser_calls = ['selector', 'selector'] if choice == 'own-records' else ['selector']
    assert order == [*chooser_calls, *classification, 'planner'] and trace['status'] == 'FAILED'
    assert trace['termination_reason'] == 'TIME_LIMIT'
    assert text == expected and trace['tool_calls'] == []


def test_invalid_selection_non_menu_fallback_needs_no_planner(client, alice, monkeypatch):
    order, trace, text = drive(client, alice, monkeypatch, 'Is a mortgage available?', 'unknown-id')
    assert order == ['selector'] and trace['answer_choice']['path'] == 'fallback'
    assert text == ANSWERS['not-loans'] and trace['input_tokens'] == 17 and trace['output_tokens'] == 4


@pytest.mark.parametrize('question,choice,failed,expected', [
    ('Hello.', '', False, ANSWERS['greeting']),
    ('My wallet was stolen.', '', False, ANSWERS['lost-card']),
    ('Could you explain the options here?', 'ANSWER:documents', False, ANSWERS['documents']),
    ('Could you check the figures for me?', 'ANSWER:own-records', True,
     'I could not check your records right now. Please retry or use the banking screens.'),
    ('Is a mortgage available?', '', True, ANSWERS['not-loans']),
    ('Could you check the figures for me?', 'ANSWER:policy', False,
     ANSWERS['policy']),
])
def test_generated_prose_is_absent_across_routes(client, alice, question, choice, failed, expected):
    from app import agent_access
    from app.agent_output import planner_answer
    from tests.test_bank_answer_selection import samples

    _, _, token = grant_for(client, alice, question)
    db = get_db()
    owner, run = agent_access.authenticate(db, token['Authorization'])
    with db.connect() as conn:
        for sample in samples():
            shown = planner_answer(conn, db, owner, run, sample, selection=choice, failed=failed)
            assert shown == expected and sample not in shown
