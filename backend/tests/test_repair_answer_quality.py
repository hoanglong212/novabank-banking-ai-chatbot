import asyncio
import json

import sqlite3

import pytest

from tests.agent_acceptance_helpers import chooser_reply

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
        assert answer['record_filter']['unapplied'] == []
        assert 'amount_min' not in answer['record_filter']['applied']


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
                result = chooser_reply(props, 'scam')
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


@pytest.mark.parametrize('confirmed', [False, True])
def test_single_safety_signal_keeps_an_authorized_record_answer(client, alice, monkeypatch, confirmed):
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

    async def filters(*args, **kwargs):
        return {'record': 'transactions', 'direction': 'incoming', 'status': None,
                'period': 'this_month', 'amount_min': None, 'amount_max': None,
                'order': None, 'count': None, 'fields': None}, False

    def handle(request):
        body = json.loads(request.content)
        if request.url.path == '/api/chat':
            assert not body['stream'] and 'tools' not in body
            properties = body['format']['properties']
            if 'safety' in properties:
                result = {'safety': 'unknown-charge'}
            elif 'needs_advice' in properties:
                result = {'needs_advice': confirmed, 'topic': 'unknown-charge' if confirmed else 'none'}
            elif 'record' in properties:
                result = {'record': 'transactions'}
            else:
                result = chooser_reply(properties, 'own-records')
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
    primary, separator, advisory = answer.partition(SAFETY_ADVISORY)
    assert primary.startswith('Your transactions.')
    assert 'direction = incoming' in primary
    if confirmed:
        assert separator and ANSWERS['unknown-charge'] in advisory
    else:
        assert not separator and ANSWERS['unknown-charge'] not in answer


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


def test_reader_validates_each_part_against_its_own_passage():
    import pytest

    chunks = [{'id': 'S1', 'text': 'Blue Workshop commissioned North Studio.'},
              {'id': 'S2', 'text': 'The fee is 18,000 VND.'}]
    party = {'item': 'Parties', 'answer': 'Blue Workshop commissioned North Studio.',
             'cited_chunk_ids': ['S1']}
    fee = {'item': 'Fee', 'answer': '18,000 VND', 'cited_chunk_ids': ['S1']}
    absent = {'item': 'Completion date', 'answer': '', 'cited_chunk_ids': []}
    result = {'items': [party, fee, absent]}

    with pytest.raises(reader.UnsupportedClaim, match='Unsupported amount'):
        reader.validate_response(json.dumps(result), chunks)
    fee['cited_chunk_ids'] = ['S2']
    verified = reader.validate_response(json.dumps(result), chunks)
    assert verified['cited_chunk_ids'] == ['S1', 'S2']
    assert 'Completion date: Not found in the cited document.' in verified['answer']


def test_model_no_answer_is_checked_once_more(monkeypatch):
    from app.documents import tables

    async def skip(question, chunks):
        return None

    requests = []

    async def request(question, chunks, correction=None):
        requests.append(correction)
        return json.dumps({'found': False, 'answer': '', 'cited_chunk_ids': []})

    monkeypatch.setattr(tables, 'calculate', skip)
    monkeypatch.setattr(reader, 'request', request)
    answer, status = asyncio.run(reader.isolate('Who was the contractor?', [{'id':'stored','text':'Notes'}]))
    assert status == 'document-isolated' and not answer['found']
    assert len(requests) == 2 and requests[1]


def test_model_filters_are_checked_against_customer_wording():
    from app.agent.record_request import Bills, supported_filters

    plan = Bills(record='bills', period='this_month', count=12, fields='amount',
                 order='newest', status='overdue', amount_min=None, amount_max=None)
    exact = supported_filters(plan, 'Give me the unpaid invoices.')
    assert exact == {'status': 'unpaid'}
    late = supported_filters(plan, 'For my past-due invoices, give just the amounts.')
    assert late == {'status': 'overdue', 'fields': 'amount'}
    assert supported_filters(plan, 'List my unpaid bills except the overdue ones.') == {'status': 'unpaid'}


@pytest.mark.parametrize('with_date', [False, True])
def test_two_document_roles_are_returned_from_their_own_passages(monkeypatch, with_date):
    from app.documents import tables

    async def facts(question):
        return {'both_parties', 'date'} if with_date else {'both_parties'}

    async def no_calculation(question, chunks):
        return None

    attempts = []

    async def party_reader(question, chunks, correction, *, multiple, party_pair, two_parties):
        assert multiple and two_parties and party_pair != with_date
        attempts.append(correction)
        items = [
            {'item': 'Client', 'answer': 'Estuary Bureau', 'cited_chunk_ids': ['S1']},
            {'item': 'Installer', 'answer': 'Sunbird Studio' if correction else '',
             'cited_chunk_ids': ['S2'] if correction else []},
        ]
        if with_date:
            items.append({'item': 'Date', 'answer': '2031-11-24', 'cited_chunk_ids': ['S3']})
        return json.dumps({'items': items})

    monkeypatch.setattr(reader, 'requested_facts', facts)
    monkeypatch.setattr(tables, 'calculate', no_calculation)
    monkeypatch.setattr(reader, 'reader_request', party_reader)
    answer, state = asyncio.run(reader.isolate('Who is the client and who installs the work?', [
        {'id': 'page-1', 'text': 'Client: Estuary Bureau'},
        {'id': 'page-2', 'text': 'Installer: Sunbird Studio'},
        {'id': 'page-3', 'text': 'Filing day: 2031-11-24'},
    ]))

    assert state == 'document-isolated'
    names = ['Client: Estuary Bureau', 'Installer: Sunbird Studio']
    assert answer['answer'].splitlines() == (names + ['Date: 2031-11-24'] if with_date else names)
    assert answer['cited_chunk_ids'] == (['page-1', 'page-2', 'page-3'] if with_date else ['page-1', 'page-2'])
    assert attempts[0] is None and len(attempts) == 2 and attempts[1]


def test_two_guidance_answers_follow_the_customers_order(client, alice, monkeypatch):
    import httpx
    from agent_service import main
    from app.customer_answers import ANSWERS
    from tests.test_week7 import grant_for

    question = 'Show me how to export an account statement, then how to save a receipt for one payment.'
    _, _, token = grant_for(client, alice, question)
    context = client.get('/api/agent/context', headers=token).json()
    context['provider'] = 'ollama'
    original = httpx.AsyncClient
    model_calls = []
    bank_calls = []

    def handle(request):
        body = json.loads(request.content)
        if request.url.path == '/api/chat':
            properties = body['format']['properties']
            assert body['messages'][-1] == {'role': 'user', 'content': context['selector_question']}
            assert 'tools' not in body
            if 'safety' in properties:
                result = {'safety': 'none'}
            elif 'task_count' in properties:
                model_calls.append('two tasks')
                result = {'task_count': 2}
            elif 'in the order asked' in body['messages'][0]['content']:
                model_calls.append('ordered')
                result = chooser_reply(properties, 'statement', 'receipt')
            else:
                model_calls.append('general')
                result = chooser_reply(properties, 'receipt', 'statement')
            return httpx.Response(200, json={'message': {'content': json.dumps(result)}})
        bank_calls.append(request.url.path)
        response = client.post(request.url.path, headers=token, json=body)
        return httpx.Response(response.status_code, json=response.json())

    monkeypatch.setattr(main.httpx, 'AsyncClient',
                        lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))

    async def consume():
        return [frame async for frame in main.run_events(token['Authorization'], context)]

    result = json.loads(asyncio.run(consume())[-1].split('data: ', 1)[1])
    assert result['message']['content'] == ANSWERS['statement'] + '\n\n' + ANSWERS['receipt']
    assert model_calls == ['general', 'ordered']
    assert bank_calls == ['/api/agent/finish']


def test_party_summary_does_not_use_the_document_heading_as_a_name():
    chunks = [{'id': 'S1', 'text': 'Equipment order\nHeron Workshop retained Marsh Foundry.'}]
    response = {'items': [
        {'item': 'First party', 'answer': 'Equipment order', 'cited_chunk_ids': ['S1']},
        {'item': 'Second party', 'answer': 'Marsh Foundry', 'cited_chunk_ids': ['S1']},
    ]}
    with pytest.raises(reader.UnsupportedClaim, match='identifies the two sides'):
        reader.validate_response(json.dumps(response), chunks, two_parties=True)


def test_verified_names_render_alongside_the_other_requested_facts():
    chunks = [{'id': 'S1', 'text': 'Equipment order\nHeron Workshop retained Marsh Foundry.\nFiled 2031-11-24.'}]
    response = {'items': [
        {'item': 'First party', 'answer': 'Heron Workshop', 'cited_chunk_ids': ['S1']},
        {'item': 'Second party', 'answer': 'Marsh Foundry', 'cited_chunk_ids': ['S1']},
        {'item': 'Filed', 'answer': '2031-11-24', 'cited_chunk_ids': ['S1']},
    ]}
    result = reader.validate_response(json.dumps(response), chunks, two_parties=True)
    assert result['answer'].splitlines() == [
        'First party: Heron Workshop', 'Second party: Marsh Foundry', 'Filed: 2031-11-24',
    ]
    response['items'] = [
        dict(entry, item=entry['answer']) for entry in response['items'][:2]
    ]
    pair = reader.validate_response(json.dumps(response), chunks, party_pair=True, two_parties=True)
    assert pair['answer'].splitlines() == ['Party 1: Heron Workshop', 'Party 2: Marsh Foundry']


def test_a_requested_date_is_copied_only_from_the_cited_passage():
    chunks = [{'id': 'S1', 'text': 'File deposited on 2030-05-16.'},
              {'id': 'S2', 'text': 'Unrelated review date: 2031-02-20.'}]
    result = {'found': True, 'answer': 'Deposit acknowledged.', 'cited_chunk_ids': ['S1']}
    asyncio.run(reader.complete_requested_date('Give the file date and what it records.', {'date'}, result, chunks))
    assert result['answer'].splitlines()[-1] == 'Date in the cited passages: 2030-05-16.'
    assert result['cited_chunk_ids'] == ['S1']
