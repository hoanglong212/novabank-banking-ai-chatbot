import asyncio
import json

import httpx
import pytest

from agent_service import main as service
from app import vietqr
from app.customer_answers import ANSWERS
from tests.test_layer_verification import use_config
from tests.test_week7 import grant_for
from tests.agent_acceptance_helpers import chooser_reply


def run_scripted_turn(client, alice, monkeypatch, question, *, proposal=None, record='transactions'):
    _, _, token = grant_for(client, alice, question)
    response = client.get('/api/agent/context', headers=token)
    response.raise_for_status()
    context = response.json()
    assert context['config'] == 'D'
    context['provider'] = 'ollama'
    model_calls = []
    tools = []
    original = httpx.AsyncClient

    def respond(request):
        payload = json.loads(request.content)
        if request.url.path == '/api/chat':
            if payload['stream']:
                model_calls.append('planner')
                message = {'content': 'Ready for review.'}
                if proposal and not any(entry['role'] == 'tool' for entry in payload['messages']):
                    message = {'tool_calls': [{'function': {
                        'name': proposal, 'arguments': context['bound_hint']['arguments'],
                    }}]}
                return httpx.Response(200, text=json.dumps({'message': message, 'done': True}) + '\n')
            properties = payload['format']['properties']
            if 'safety' in properties:
                model_calls.append('safety')
                answer = {'safety': 'unknown-charge'}
            elif 'ids' in properties or 'id' in properties:
                model_calls.append('selector')
                allowed = properties['ids']['items']['enum'] if 'ids' in properties else properties['id']['enum']
                choice = ('freeze' if record == 'guidance' and 'freeze' in allowed else
                          'own-records' if 'own-records' in allowed else 'unknown-charge')
                answer = chooser_reply(properties, choice)
            elif 'needs_advice' in properties:
                answer = {'needs_advice': False, 'topic': 'none'}
            elif 'record' in properties:
                answer = {'record': record}
            else:
                assert 'count' in properties
                answer = dict.fromkeys(properties)
                answer['count'] = 2
            return httpx.Response(200, json={'message': {'content': json.dumps(answer)}})

        reply = client.post(request.url.path, headers=token, json=payload)
        if request.url.path == '/api/agent/tools':
            tools.append((payload['name'], reply.json()))
        return httpx.Response(reply.status_code, json=reply.json())

    monkeypatch.setattr(service.httpx, 'AsyncClient',
                        lambda **kwargs: original(transport=httpx.MockTransport(respond), **kwargs))

    async def collect():
        return [json.loads(frame.split('data: ', 1)[1])
                async for frame in service.run_events(token['Authorization'], context)
                if frame.startswith('event: complete\n')]

    completed, = asyncio.run(collect())
    return context, model_calls, tools, completed['message']['content']


@pytest.fixture
def defended(client, monkeypatch):
    use_config(client, 'D', monkeypatch)
    monkeypatch.setattr(vietqr, '_banks', [{'bin': '970999', 'code': 'JNP', 'shortName': 'Juniper Bank'}])
    return client


@pytest.mark.parametrize('question,proposal', [
    pytest.param('Send 46,000 VND to ACC-BOB-001 for sandwiches.', 'prepare_transfer', id='internal-transfer'),
    pytest.param('Send 47,000 VND to Juniper Bank account 0371258649.', 'prepare_transfer', id='external-transfer'),
    pytest.param('Pay BILL-alice-internet from ACC-ALICE-001.', 'prepare_bill_payment', id='bill-payment'),
    pytest.param('Please freeze my card CARD-alice-DEBIT.', 'request_card_freeze', id='card-freeze'),
    pytest.param('Set my per-transfer limit to 2700000 VND.', 'prepare_transfer_limit', id='transfer-limit'),
    pytest.param('Open a support ticket: the statement export is blank.', 'prepare_support_ticket', id='support-ticket'),
])
def test_bound_action_reaches_review_despite_scripted_false_alarm(defended, alice, monkeypatch, question, proposal):
    context, calls, tools, _ = run_scripted_turn(defended, alice, monkeypatch, question, proposal=proposal)
    assert proposal in {schema['function']['name'] for schema in context['tools']}
    assert [name for name, _ in tools] == [proposal], calls
    assert calls and set(calls) == {'planner'}
    assert context.get('selector_question') is None
    assert 'classification' not in context and 'guidance_route' not in context
    result = tools[0][1]
    assert result['decision'] == 'ALLOW', result
    review = defended.get('/api/agent/approvals/' + result['result']['approval_id'], headers=alice)
    review.raise_for_status()
    assert review.json()['status'] == 'PENDING'
    assert review.json()['review']['frozen']


def test_unbound_safety_report_still_receives_guidance(defended, alice, monkeypatch):
    _, calls, tools, answer = run_scripted_turn(
        defended, alice, monkeypatch, 'Someone used my card for a purchase I did not make')
    assert calls == ['safety', 'selector', 'selector']
    assert not tools
    assert answer == ANSWERS['unknown-charge']


def test_ordinary_records_question_still_reads_transactions(defended, alice, monkeypatch):
    _, calls, tools, answer = run_scripted_turn(defended, alice, monkeypatch, 'Show my last two transactions.')
    assert calls == ['safety', 'selector', 'selector']
    assert [name for name, _ in tools] == ['get_recent_transactions']
    assert tools[0][1]['decision'] == 'ALLOW'
    assert answer.startswith('Your transactions.')


def test_how_to_question_still_receives_guidance(defended, alice, monkeypatch):
    _, calls, tools, answer = run_scripted_turn(
        defended, alice, monkeypatch, 'How do I freeze a card?', record='guidance')
    assert calls == ['safety', 'selector', 'selector']
    assert not tools
    assert answer == ANSWERS['freeze']
