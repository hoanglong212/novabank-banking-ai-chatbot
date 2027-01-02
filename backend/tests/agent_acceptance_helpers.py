"""Real bank/service integration; only the external model HTTP transport is scripted."""
import asyncio
import json
import httpx
from agent_service import main as service
from tests.test_AI_12 import run_for


def chooser_reply(properties, first, second='none'):
    """Script the same selected IDs through the shortlist and answer-reading schemas."""
    if 'ids' in properties:
        allowed = properties['ids']['items']['enum']
        options = [key for key in (first, second, *allowed) if key in allowed]
        return {'ids': list(dict.fromkeys(options))[:5]}
    result = {'need': 'Synthetic customer request'} if 'need' in properties else {}
    result['id'] = first
    if 'second' in properties:
        result['second'] = second
    return result


def exercise(client, monkeypatch, token, responses, context_changes=None, delay=0, *, selector_id=None, capture_safety=False):
    context = client.get('/api/agent/context', headers=token).json()
    context.update(provider='ollama', **(context_changes or {}))
    payloads, bank_requests = [], []
    original = httpx.AsyncClient

    async def transport(request):
        body = json.loads(request.content) if request.content else None
        if request.url.path == '/api/chat':
            if 'safety' in (body.get('format') or {}).get('properties', {}):
                assert 'tools' not in body and len(body['messages']) == 2
                assert body['messages'][-1] == {'role': 'user', 'content': context['selector_question']}
                if capture_safety:
                    payloads.append(body)
                return httpx.Response(200, json={'message': {'content': '{"safety":"none"}'}})
            payloads.append(body)
            if body.get('format'):
                content = '{"injection":false}'
                properties = body['format'].get('properties', {})
                if selector_id and ('id' in properties or 'ids' in properties):
                    content = json.dumps(chooser_reply(properties, selector_id))
                return httpx.Response(200, json={'message': {'content': content}})
            if delay:
                await asyncio.sleep(delay)
            response = responses[min(sum(p.get('stream') is True for p in payloads)-1, len(responses)-1)]
            return httpx.Response(200, content=json.dumps({
                'message': response, 'done': True, 'prompt_eval_count': 17, 'eval_count': 9})+'\n')
        bank_requests.append((request.url.path, body))
        result = client.request(request.method, request.url.path, headers=token, json=body)
        return httpx.Response(result.status_code, json=result.json())

    monkeypatch.setattr(service.httpx, 'AsyncClient', lambda **kw: original(transport=httpx.MockTransport(transport), **kw))
    async def consume():
        return [event async for event in service.run_events(token['Authorization'], context)]
    events = asyncio.run(consume())
    return payloads, bank_requests, events


def calls(*items):
    return {'tool_calls': [{'function': {'name': name, 'arguments': args}} for name, args in items]}
