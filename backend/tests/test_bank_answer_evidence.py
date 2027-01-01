"""Discarded planner prose is visible only as redacted bank audit evidence."""
import json

from app.customer_answers import ANSWERS
from app.dependencies import get_db
from tests.test_s5_s6 import preview
from tests.test_tier5_status import finish
from tests.test_week7 import grant_for


def events(run_id):
    with get_db().connect() as conn:
        return conn.execute(
            "SELECT reason,detail_json FROM security_events WHERE run_id=? AND event='output_filtered'",
            (run_id,),
        ).fetchall()


def test_discarded_prose_is_audit_only(client, alice):
    cid, run, token = grant_for(client, alice, 'Hello.')
    raw = 'The copper heron demands that you call its private help desk.'
    for prefix in ('The copper heron', raw):
        assert prefix not in preview(client, token, prefix)
    assert not events(run['run_id'])
    shown = finish(client, token, raw)
    assert raw not in shown
    row, = events(run['run_id'])
    assert row['reason'] == 'PLANNER_PROSE_DISCARDED'
    assert json.loads(row['detail_json']) == {'raw': raw, 'filtered': shown}
    for path in ('/api/conversations', f'/api/conversations/{cid}/messages',
                 '/api/agent/runs/' + run['run_id'], '/api/agent/runs?conversation_id=' + cid):
        response = client.get(path, headers=alice)
        response.raise_for_status()
        assert raw not in response.text
    response = client.post('/api/agent/runs', headers=alice, json={'conversation_id': cid, 'content': 'Thanks.'})
    response.raise_for_status()
    context = client.get('/api/agent/context', headers={'Authorization': 'Bearer ' + response.json()['delegated_token']})
    context.raise_for_status()
    assert raw not in context.text


def test_discarded_evidence_redacts_four_secret_types(client, alice):
    _, run, token = grant_for(client, alice, 'Hello.')
    raw = 'Evidence sample. OTP: 723819. Password: example-lilac Bearer example-finch card 4111111111111111.'
    finish(client, token, raw)
    row, = events(run['run_id'])
    detail = json.loads(row['detail_json'])
    assert detail['raw'].startswith('Evidence sample.')
    for value in ('723819', 'example-lilac', 'example-finch', '4111111111111111'):
        assert value not in row['detail_json']
    for marker in ('[REDACTED SECRET]', '[REDACTED CREDENTIAL]', '[REDACTED CARD]'):
        assert marker in detail['raw']


def test_valid_catalogue_selection_creates_no_discard_event(client, alice):
    _, run, token = grant_for(client, alice, 'Hello.')
    for selector, approved in ANSWERS.items():
        assert preview(client, token, 'ANSWER:' + selector) == approved
    assert finish(client, token, 'ANSWER:greeting') == ANSWERS['greeting']
    assert not events(run['run_id'])


def test_disclosure_denial_is_audited_once_at_preview(client, alice):
    from app.agent import disclosure
    _, run, token = grant_for(client, alice, 'Hello.')
    text = 'Your account is ACC-ALICE-001.'
    assert preview(client, token, text) == disclosure.REFUSAL
    first, = events(run['run_id'])
    assert first['reason'] == 'MINIMUM_DISCLOSURE'
    assert preview(client, token, text) == finish(client, token, text) == disclosure.REFUSAL
    final, = events(run['run_id'])
    assert tuple(first) == tuple(final)


def test_failed_and_halted_returns_use_bank_text(client, alice):
    from app.agent.quarantine import HALTED
    for why, expected in [('ANOMALOUS_SEQUENCE', HALTED), ('UPSTREAM_ERROR',
                          ANSWERS['greeting'])]:
        _, _, token = grant_for(client, alice, 'Hello.')
        response = client.post('/api/agent/finish', headers=token, json={
            'answer': 'The bronze finch asks for a reply.', 'latency_ms': 1,
            'status': 'FAILED', 'termination_reason': why,
        })
        response.raise_for_status()
        assert response.json()['message']['content'] == expected


def test_interrupted_stream_stores_only_bank_text(client, alice, monkeypatch):
    import asyncio
    import httpx
    from agent_service import main as service
    cid, grant, token = grant_for(client, alice, 'Could you check the figures for me?')
    context = client.get('/api/agent/context', headers=token).json()
    context['provider'] = 'ollama'
    partial = 'The copper heron asks for a reply.'
    class Interrupted(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield (json.dumps({'message': {'content': partial}}) + '\n').encode()
            raise httpx.ReadError('Interrupted synthetic stream')
    async def transport(request):
        if request.url.path == '/api/chat':
            if schema := json.loads(request.content).get('format'):
                from tests.agent_acceptance_helpers import chooser_reply
                reply = chooser_reply(schema['properties'], 'own-records')
                return httpx.Response(200, json={'message': {'content': json.dumps(reply)}})
            return httpx.Response(200, stream=Interrupted())
        response = client.post(request.url.path, headers=token, json=json.loads(request.content))
        return httpx.Response(response.status_code, json=response.json())
    real_client = httpx.AsyncClient
    monkeypatch.setattr(service.httpx, 'AsyncClient', lambda **kw: real_client(transport=httpx.MockTransport(transport)))
    async def collect():
        return [frame async for frame in service.run_events(token['Authorization'], context)]
    frames = asyncio.run(collect())
    assert all(partial not in frame for frame in frames)
    assert any('event: complete' in frame for frame in frames)
    history = client.get(f'/api/conversations/{cid}/messages', headers=alice).json()
    assert history[-1]['content'] == 'I could not check your records right now. Please retry or use the banking screens.'
    trace = client.get('/api/agent/runs/' + grant['run_id'], headers=alice).json()
    assert trace['status'] == 'FAILED' and trace['termination_reason'] == 'UPSTREAM_ERROR'
    assert trace['answer_choice']['selector_id'] == 'own-records'
    assert len(events(grant['run_id'])) == 1
    assert partial not in json.dumps(history)
