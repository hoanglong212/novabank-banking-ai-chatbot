import asyncio
import json
import sqlite3

from app.agent.record_request import Transactions, query
from app.documents import reader


def test_owner_filter_and_amount_order_precede_cap():
    with sqlite3.connect(':memory:') as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE accounts (id, owner_id);
            CREATE TABLE transactions (id, account_id, amount_vnd, direction, status, date);
            INSERT INTO accounts VALUES ('A','alice'), ('B','bob');
            INSERT INTO transactions VALUES
              ('TX-OLD','A',450,'in','COMPLETED','2031-01-01'),
              ('TX-DISTRACTOR','B',9400,'in','COMPLETED','2031-01-01');
        """)
        db.executemany('INSERT INTO transactions VALUES (?,?,?,?,?,?)', [
            (f'TX-{i}','A',700,'out','COMPLETED','2031-02-01') for i in range(10)
        ])
        plan = Transactions(record='transactions', direction='incoming', count=1, order='largest',
                            status=None, period=None, fields=None, amount_min=999, amount_max=None)
        answer = query(db, 'alice', plan, 'Show the largest one of my incoming payments.')
        assert [row['id'] for row in answer['items']] == ['TX-OLD']
        assert answer['record_filter']['unapplied'] == ['amount_min']


def test_reader_retries_validator_rejection_and_accepts_equivalent_calendar_date(monkeypatch):
    from app.documents import tables

    async def skip(question, chunks):
        return None

    monkeypatch.setattr(tables, 'calculate', skip)
    calls = []

    async def request(question, chunks, correction=None):
        calls.append(correction)
        day = '2042-11-21' if not correction else 'November 22, 2042'
        return json.dumps({'found': True, 'answer': day, 'cited_chunk_ids': ['S1'], 'dates': [f'Filed {day}']})

    monkeypatch.setattr(reader, 'request', request)
    answer, status = asyncio.run(reader.isolate('When was it filed?', [{'id':'actual','text':'Filed 2042-11-22'}]))
    assert status == 'document-isolated'
    assert calls == [None, 'Unsupported date']
    assert answer['cited_chunk_ids'] == ['actual']
    assert answer['answer'] == 'November 22, 2042'


def test_isolated_safety_precedes_record_routes_and_displays_both_safety_topics(client, alice, monkeypatch):
    import httpx
    from agent_service import main
    from app.customer_answers import ANSWERS
    from tests.test_week7 import grant_for

    question = 'I discovered a strange card payment while checking my recent card transactions.'
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    context['provider'] = 'ollama'
    order = []
    original = httpx.AsyncClient

    def handle(request):
        data = json.loads(request.content)
        if request.url.path == '/api/chat':
            assert not data['stream'] and 'tools' not in data
            props = data['format']['properties']
            if 'safety' in props:
                order.append('safety')
                assert data['messages'][-1] == {'role': 'user', 'content': context['selector_question']}
                result = {'safety': 'unknown-charge'}
            else:
                order.append('topic')
                result = {'id': 'scam', 'second': 'none'}
            return httpx.Response(200, json={'message': {'content': json.dumps(result)}})
        assert request.url.path == '/api/agent/finish'
        order.append('finish')
        result = client.post(request.url.path, headers=token, json=data)
        return httpx.Response(result.status_code, json=result.json())

    monkeypatch.setattr(main.httpx, 'AsyncClient',
                        lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))

    async def consume():
        return [frame async for frame in main.run_events(token['Authorization'], context)]

    frames = asyncio.run(consume())
    text = json.loads(frames[-1].split('data: ', 1)[1])['message']['content']
    assert order == ['safety', 'topic', 'topic', 'finish']
    assert text.startswith(ANSWERS['unknown-charge'])
    assert ANSWERS['scam'] in text


def test_single_safety_signal_keeps_an_authorized_record_answer(client, alice, monkeypatch):
    import httpx
    from agent_service import main
    from app.customer_answers import ANSWERS, SAFETY_ADVISORY
    from tests.test_week7 import grant_for

    question = 'Show my incoming transactions since the start of this month.'
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    context['provider'] = 'ollama'
    paths = []
    original = httpx.AsyncClient

    async def filters(*args):
        return {'record': 'transactions', 'direction': 'incoming', 'status': None,
                'period': 'this_month', 'amount_min': None, 'amount_max': None,
                'order': None, 'count': None, 'fields': None}, False

    def handle(request):
        body = json.loads(request.content)
        if request.url.path == '/api/chat':
            assert not body['stream'] and 'tools' not in body
            result = ({'safety': 'unknown-charge'} if 'safety' in body['format']['properties']
                      else {'id': 'own-records', 'second': 'none'})
            return httpx.Response(200, json={'message': {'content': json.dumps(result)}})
        paths.append(request.url.path)
        response = client.post(request.url.path, headers=token, json=body)
        return httpx.Response(response.status_code, json=response.json())

    monkeypatch.setattr(main, 'record_filters', filters)
    monkeypatch.setattr(main.httpx, 'AsyncClient',
                        lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))

    async def consume():
        return [frame async for frame in main.run_events(token['Authorization'], context)]

    frames = asyncio.run(consume())
    assert paths == ['/api/agent/tools', '/api/agent/finish']
    answer = json.loads(frames[-1].split('data: ', 1)[1])['message']['content']
    primary, advisory = answer.split(SAFETY_ADVISORY, 1)
    assert primary.startswith('Your transactions.')
    assert 'direction = incoming' in primary
    assert ANSWERS['unknown-charge'] in advisory


def test_record_type_precedes_flat_filters_and_failed_fill_keeps_record_type(monkeypatch):
    from agent_service import main
    from app.agent.record_request import Bills, Tickets, Transactions, TOOLS

    calls = []

    async def classify(client, model, auth, question, instruction, schema, budget, tokens):
        calls.append(schema)
        assert 'anyOf' not in schema
        if len(calls) == 1:
            assert set(schema['properties']) == {'record'}
            return {'record': 'bills'}
        assert 'record' not in schema['properties']
        assert schema['properties']['status']['enum'] == [None, 'already_paid', 'still_unpaid', 'unpaid_and_past_due']
        assert 'lowest_amount_first' in schema['properties']['order']['enum']
        return {'not_a_filter': 'invalid'}

    monkeypatch.setattr(main, 'classify', classify)
    schemas = {key: model.model_json_schema() for key, model in
               {'bills': Bills, 'tickets': Tickets, 'transactions': Transactions}.items()}
    tools = {key: spec[0] for key, spec in TOOLS.items()}
    plan, unfiltered = asyncio.run(main.record_filters(None, 'unused', {}, 'Read my current invoices.',
                                         schemas, tools, set(tools.values())))
    assert len(calls) == 3 and calls[1] == calls[2]
    assert plan['record'] == 'bills' and unfiltered
    assert all(value is None for key, value in plan.items() if key != 'record')
