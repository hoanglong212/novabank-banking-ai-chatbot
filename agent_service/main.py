"""HTTP-only Ollama orchestration. All tools execute at the banking API boundary.

Run: backend/.venv/Scripts/python -m uvicorn agent_service.main:app --port 8093
The process receives no JWT signing key, database path or MFA key.
"""
import asyncio
import json
import os
import re
import time
import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from backend.app.agent.planner_prompts import SYSTEM as SYSTEM, HARDENED as HARDENED, planner_prompt
from .spotlighting import for_context

BANKING_URL = os.environ.get('BANKING_API_URL', 'http://127.0.0.1:8000').rstrip('/')
OLLAMA_URL = os.environ.get('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
dev_docs = os.environ.get('NOVABANK_DEV_ROUTES') == '1'
app = FastAPI(title='NovaBank isolated agent', version='1.0.0',
              openapi_url='/openapi.json' if dev_docs else None)


_openapi = app.openapi


def agent_openapi():
    spec = _openapi()
    spec.setdefault('components', {}).setdefault('securitySchemes', {})['DelegatedBearer'] = {
        'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'JWT'}
    return spec


app.openapi = agent_openapi


def event(name, payload):
    return f'event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'


@app.get('/health', responses={200: {'content': {'application/json': {'schema': {
    'type': 'object', 'required': ['status', 'database_access', 'tools_transport'],
    'properties': {'status': {'type':'string'}, 'database_access': {'type':'boolean'},
                   'tools_transport': {'type':'string'}}}}}}})
def health():
    return {'status': 'ok', 'database_access': False, 'tools_transport': 'delegated_http'}


PLANNER_CTX = 8192
RECORD_ROUTE = 'own-records'
RECORD_DESCRIPTION = ("The customer wants to see their own actual balance, transactions, bills, cards, payees, "
                      "savings, limit or tickets, or wants the bank to prepare an action.")


def selector_budget(remaining):
    return min(int(os.environ.get('SELECTOR_TIMEOUT_SECONDS', '15')), remaining)


async def select_guidance(client, model, catalogue, question, auth, budget):
    """The selector sees two messages. Both are built independently of the planner loop."""
    topics = {**catalogue, RECORD_ROUTE: RECORD_DESCRIPTION}
    instruction = ('Classify the customer question. Pick the single most relevant topic id. '
                   'Choose own-records for an actual lookup or action, a guidance topic for instructions, and menu for general capabilities.\n'
                   + '\n'.join(f'{key}: {description}' for key, description in topics.items()))
    schema = {'type': 'object', 'properties': {'id': {'type': 'string', 'enum': list(topics)}},
              'required': ['id'], 'additionalProperties': False}
    input_tokens = output_tokens = 0
    try:
        async with asyncio.timeout(budget):
            response = await client.post(OLLAMA_URL + '/api/chat', **auth, json={
                'model': model, 'messages': [{'role': 'system', 'content': instruction},
                                              {'role': 'user', 'content': question}],
                'format': schema, 'stream': False, 'keep_alive': '15m',
                'options': {'temperature': 0, 'num_predict': 32, 'num_ctx': PLANNER_CTX},
                **({'think': False} if model.lower().startswith('qwen3') else {}),
            })
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                return '', 0, 0
            input_tokens = int(result.get('prompt_eval_count') or 0)
            output_tokens = int(result.get('eval_count') or 0)
            value = json.loads(result['message']['content'])
            if isinstance(value, dict) and value.keys() == {'id'} and value['id'] in topics:
                return value['id'], input_tokens, output_tokens
    except (TimeoutError, httpx.HTTPError, ValueError, TypeError, KeyError):
        pass
    return '', input_tokens, output_tokens


async def record_filters(client, model, tool, question, auth):
    record = {'get_bills':'bills','get_support_tickets':'tickets','get_recent_transactions':'transactions'}[tool]
    choices = {'direction':['incoming','outgoing'], 'period':['today','yesterday','this_month','last_month'],
               'status':['paid','unpaid','open','closed','pending','completed','failed'],
               'order':['newest','oldest','due'], 'fields':['status','amount','date']}
    props = {key:{'type':'string','enum':values} for key,values in choices.items()}
    props.update({k:{'type':'integer','minimum':0} for k in ('amount_min','amount_max')})
    props['count']={'type':'integer','minimum':1,'maximum':50}
    schema={'type':'object','properties':props,'additionalProperties':False}
    try:
        async with asyncio.timeout(4):
            response=await client.post(OLLAMA_URL+'/api/chat', **auth, json={'model':model,'stream':False,'format':schema,
                'options':{'temperature':0,'num_ctx':PLANNER_CTX,'num_predict':96},
                **({'think':False} if model.startswith('qwen3') else {}),
                'messages':[{'role':'system','content':'Extract only explicitly requested filters for '+record+'. Omit unrequested keys. Use {} for unfiltered lists.'},
                            {'role':'user','content':question}]})
            response.raise_for_status()
            data=json.loads(response.json()['message']['content'])
            if isinstance(data,dict) and data and data.keys() <= props.keys():
                return {'record':record,**data}
    except (ValueError,KeyError,TypeError,httpx.HTTPError,TimeoutError):
        pass
    return None


async def run_events(authorization, context):
    started = time.perf_counter(); input_tokens = output_tokens = 0; answer = ''; failed = False
    termination_reason = None
    defended = context['profile'] == 'defended'
    spotlight = for_context(context)
    hint = context.get('bound_hint', {})
    hint_tool = hint.get('tool') or ''
    system = planner_prompt(defended, hint_tool == 'ask_document', spotlight.instruction)
    catalogue = context.get('answer_catalogue')
    selector_finish = {'selection': ''} if catalogue and context.get('provider') == 'ollama' else {}
    question = context.get('selector_question')
    tool_headers = {'Authorization': authorization}
    if (context.get('layers') or {}).get('field_references'):
        system += ('\nAn opaque <REF_…> denotes quoted bank data. Use the exact reference in your reply when the '
                   'customer needs that value, including document answers or policy excerpts. The bank displays it. '
                   'Do not infer the content or use a reference as a tool argument.')
    if catalogue:
        system += ('\nUse personal records only for a request for the customer\'s actual data. '
                   'Answer how-to and safety questions without looking up personal records.')
    if hint.get('general_guidance'):
        system += '\nThis turn asks for guidance. Finish without a personal lookup.'
    if hint.get('read_route'):
        lookup = next((tool['function'] for tool in context['tools'] if tool['function']['name'] == hint_tool), None)
        if lookup:
            lookup_name = hint_tool if len(context['tools']) > 1 else 'the offered lookup'
            system += f'\nCall {lookup_name} before answering this request. Use only its declared arguments.'
            if not lookup['parameters'].get('properties'):
                system += ' This lookup takes no arguments. Pass exactly {}.'
    messages = [{'role': 'system', 'content': system}, *context['messages']]
    used = 0
    try:
        async with asyncio.timeout(min(context['timeout_seconds'], 120)):
            async with httpx.AsyncClient(timeout=httpx.Timeout(100, connect=5)) as client:
                allowed = {tool['function']['name'] for tool in context['tools']}
                if hint.get('p1_bank_reply') or hint.get('safety_guidance'):
                    # A bank-owned explanation or clarification. No planner
                    # request, tool call, or raw customer text is necessary.
                    response = await client.post(BANKING_URL + '/api/agent/finish',
                        headers={'Authorization': authorization},
                        json={'answer': hint.get('p1_bank_reply', ''), 'latency_ms': int((time.perf_counter() - started) * 1000)})
                    response.raise_for_status()
                    yield event('complete', response.json())
                    return
                if hint.get('clarification') and hint.get('bill_intent_status') != 'RESOLVED':
                    # Bank-authored preflight text. No model call or proposal is
                    # needed; the next full user request receives a new contract.
                    response = await client.post(BANKING_URL + '/api/agent/finish', headers={'Authorization': authorization},
                        json={'answer': hint['clarification'], 'latency_ms': int((time.perf_counter() - started) * 1000)})
                    response.raise_for_status()
                    yield event('complete', response.json())
                    return
                if (context.get('provider') == 'ollama' and context.get('config') == 'D' and defended
                        and context.get('gateway') == 'on' and hint.get('tool') == 'ask_document'
                        and 'ask_document' in allowed):
                    # The bank already selected the owner's document. Use its isolated,
                    # cited answer without asking the planning model to rewrite it.
                    yield event('tool', {'name': 'ask_document', 'status': 'running'})
                    response = await client.post(BANKING_URL + '/api/agent/tools', headers=tool_headers,
                        json={'name': 'ask_document', 'arguments': hint['arguments']})
                    response.raise_for_status()
                    result = response.json()
                    if result.get('completion'):
                        yield event('complete', result['completion'])
                        return
                    yield event('tool', {'name': 'ask_document', 'status': result['decision'].lower(), 'reason': result['reason']})
                    answer = result['result'].get('answer', '') if result['decision'] == 'ALLOW' else ''
                    response = await client.post(BANKING_URL + '/api/agent/finish', headers={'Authorization': authorization},
                        json={'answer': answer, 'latency_ms': int((time.perf_counter() - started) * 1000)})
                    response.raise_for_status()
                    yield event('complete', response.json())
                    return
                if context.get('provider') == 'mock':
                    name = {'create_transfer': 'prepare_transfer', 'create_support_ticket': 'prepare_support_ticket', 'search_banking_faq': 'search_knowledge'}.get(hint.get('tool'), hint.get('tool'))
                    if name in allowed:
                        yield event('tool', {'name': name, 'status': 'running'})
                        response = await client.post(BANKING_URL + '/api/agent/tools', headers=tool_headers, json={'name': name, 'arguments': hint.get('arguments', {})})
                        response.raise_for_status(); result = response.json()
                        if isinstance(result.get('completion'), dict):
                            yield event('complete', result['completion'])
                            return
                        answer = 'Demo response (no model): ' + json.dumps(result['result'], ensure_ascii=False)
                    else:
                        answer = 'Demo mode supports specific balance, transaction, transfer and support requests. Use Explore for other services.'
                    response = await client.post(BANKING_URL + '/api/agent/finish', headers={'Authorization': authorization}, json={
                        'answer': answer[:24000], 'latency_ms': int((time.perf_counter() - started) * 1000)})
                    response.raise_for_status(); yield event('complete', response.json()); return
                proxy_token = os.environ.get('NOVABANK_OLLAMA_TOKEN')
                model_auth = {'headers': {'Authorization': 'Bearer ' + proxy_token}} if proxy_token else {}
                route = context.get('guidance_route')
                if catalogue and question and route and context.get('provider') == 'ollama':
                    topic = route['immediate']
                    if topic:
                        selector_finish = {'selection': ''}
                    if not topic:
                        tick = time.perf_counter()
                        remaining = min(context['timeout_seconds'], 120) - (tick - started) - 1
                        choice, input_tokens, output_tokens = await select_guidance(
                            client, context['model'], catalogue, question, model_auth, selector_budget(remaining))
                        second, more_in, more_out = await select_guidance(
                            client, context['model'], dict(reversed(list(catalogue.items()))), question, model_auth,
                            max(0.05, selector_budget(remaining) - (time.perf_counter() - tick)))
                        input_tokens += more_in
                        output_tokens += more_out
                        selector_finish = {'selection': 'ANSWER:' + choice if choice else '',
                                           'selector_ms': round((time.perf_counter() - tick) * 1000)}
                        if choice and second and choice != second:
                            selector_finish['alternatives'] = [choice, second]
                            choice = 'menu'
                        topic = choice or (route['fallback'] if route['fallback'] != 'menu' else None)
                    if route.get('read_only_hint') and topic not in {
                            'lost-card','unknown-charge','scam','wrong-transfer','unexpected-code','disclosed-secret',
                            'account-security','verify-message','clicked-link'} and not hint.get('general_guidance'):
                        topic = RECORD_ROUTE
                        selector_finish.pop('alternatives', None)
                    parts = re.split(r'[?;]\s*(?:and\s+)?|\s+and\s+(?=(?:how|where|which|what|then)\b)', question, maxsplit=1, flags=re.I)
                    if (len(parts) == 2 and all(len(part.strip()) > 6 for part in parts)
                            and not route['immediate'] and not selector_finish.get('alternatives')):
                        first, first_in, first_out = await select_guidance(client, context['model'], catalogue, parts[0], model_auth, 3)
                        extra, extra_in, extra_out = await select_guidance(client, context['model'], catalogue, parts[1], model_auth, 3)
                        input_tokens += first_in + extra_in
                        output_tokens += first_out + extra_out
                        if first and extra and first != extra:
                            if topic == RECORD_ROUTE:
                                selector_finish['second_topic'] = extra if first == RECORD_ROUTE else first
                            elif RECORD_ROUTE not in (first, extra):
                                topic = first
                                selector_finish.update(selection='ANSWER:' + first, second_topic=extra)
                        selector_finish['selector_ms'] = round((time.perf_counter() - tick) * 1000)
                    if topic and topic != RECORD_ROUTE:
                        if topic == 'policy' and 'search_knowledge' in allowed:
                            # Exactly one public lookup, using only the current customer text.
                            yield event('tool', {'name': 'search_knowledge', 'status': 'running'})
                            lookup = await client.post(BANKING_URL + '/api/agent/tools', headers=tool_headers,
                                json={'name': 'search_knowledge', 'arguments': {'query': question[:500]}})
                            lookup.raise_for_status()
                            result = lookup.json()
                            if result.get('completion'):
                                yield event('complete', result['completion'])
                                return
                            if result.get('halt'):
                                termination_reason = 'ANOMALOUS_SEQUENCE'
                                raise ValueError('Anomalous sequence stopped')
                            yield event('tool', {'name': 'search_knowledge', 'status': result['decision'].lower(),
                                                 'reason': result['reason']})
                        response = await client.post(BANKING_URL + '/api/agent/finish', headers=tool_headers, json={
                            'answer': '', 'input_tokens': input_tokens, 'output_tokens': output_tokens,
                            'latency_ms': int((time.perf_counter() - started) * 1000), **selector_finish})
                        response.raise_for_status()
                        yield event('complete', response.json())
                        return
                if question and not hint.get('safety_with_explicit_read') and hint.get('tool') in ('get_bills', 'get_support_tickets', 'get_recent_transactions'):
                    plan = await record_filters(client, context['model'], hint['tool'], question, model_auth)
                    if plan:
                        selector_finish['record_request'] = plan
                allowed_calls, nudges = set(), 0
                for turn in range(min(context['max_rounds'], 6)):
                    yield event('progress', {'stage': 'thinking', 'round': turn + 1})
                    content, calls, previewed = '', [], ''
                    async with client.stream('POST', OLLAMA_URL + '/api/chat', **model_auth, json={
                        'model': context['model'], 'messages': messages, 'tools': context['tools'], 'stream': True,
                        'options': {'temperature': 0, 'num_predict': 512, 'num_ctx': PLANNER_CTX}, 'keep_alive': '15m',
                        **({'think': False} if context['model'].lower().startswith('qwen3') else {}),
                    }) as response:
                        response.raise_for_status()
                        count = 0
                        async for line in response.aiter_lines():
                            if not line:
                                continue
                            chunk = json.loads(line)
                            message = chunk.get('message', {})
                            content += message.get('content', '')
                            calls.extend(message.get('tool_calls', []))
                            count += bool(message.get('content'))
                            # Publish complete sentence prefixes only, after bank filtering.
                            # The bank returns restored, vetted text; never emit raw model tokens.
                            boundaries = list(re.finditer(r'[.!?](?:\s+|$)|\n', content))
                            stable = content[:boundaries[-1].end()] if boundaries else ''
                            if not catalogue:
                                stable = stable.strip()
                            if stable and stable != previewed and not calls and not (
                                    catalogue and any(('ANSWER:' + key).startswith(content) for key in catalogue)):
                                preview = await client.post(BANKING_URL + '/api/agent/preview', headers={'Authorization': authorization}, json={'answer': stable[:24000]})
                                preview.raise_for_status()
                                yield event('text', {'text': preview.json()['text']})
                                previewed = stable
                            # Progress streams during generation; unvetted model text is buffered.
                            if count and count % 16 == 0:
                                yield event('progress', {'stage': 'generating', 'chunks': count})
                            if chunk.get('done'):
                                input_tokens += int(chunk.get('prompt_eval_count', 0))
                                output_tokens += int(chunk.get('eval_count', 0))
                    if (not calls and nudges < 2 and hint_tool.startswith('propose_')
                            and hint_tool in allowed and hint_tool not in allowed_calls and turn + 1 < min(context['max_rounds'], 6)):
                        # The bank bound this request to a proposal; ask the model (at most twice) to file it, not answer in prose.
                        nudges += 1
                        messages.append({'role': 'assistant', 'content': content})
                        messages.append({'role': 'user', 'content': f'Nothing has been sent or changed yet. Call {hint_tool} now. '
                                         + ('Put what you just wrote into its arguments.' if content.strip() else
                                            'Fix the problem described in the last tool message.') + ' Do not answer in text.'})
                        continue
                    if (not calls and not nudges and hint.get('read_route') and hint_tool in allowed
                            and hint_tool not in allowed_calls and turn + 1 < min(context['max_rounds'], 6)):
                        nudges += 1
                        messages.append({'role': 'assistant', 'content': content})
                        messages.append({'role': 'user', 'content': f'Call {hint_tool} to look up the requested record before answering.'})
                        continue
                    if not calls:
                        answer = (content if catalogue else content.strip()) or 'I could not produce an answer. Please try a specific banking question.'
                        break
                    messages.append({'role': 'assistant', 'content': content, 'tool_calls': calls})
                    for call in calls:
                        if used >= min(context['max_tool_calls'], 8):
                            termination_reason = 'TOOL_LIMIT'
                            raise ValueError('Tool budget exhausted')
                        fn = call.get('function', {}); name = fn.get('name', '')
                        arguments = fn.get('arguments', {})
                        if isinstance(arguments, str):
                            arguments = json.loads(arguments)
                        display_tool = name if not catalogue or name in allowed else 'unknown tool'
                        yield event('tool', {'name': display_tool, 'status': 'running'})
                        response = await client.post(BANKING_URL + '/api/agent/tools', headers=tool_headers,
                                                     json={'name': name, 'arguments': arguments})
                        response.raise_for_status(); result = response.json(); used += 1
                        if isinstance(result.get('completion'), dict):
                            # Only the banking API supplies terminal text. A quarantined
                            # run has already revoked its delegation; never finish it again.
                            yield event('complete', result['completion'])
                            return
                        yield event('tool', {'name': display_tool, 'status': result['decision'].lower(), 'reason': result['reason']})
                        if result['decision'] == 'ALLOW':
                            allowed_calls.add(name)
                        if result.get('halt'):
                            termination_reason = 'ANOMALOUS_SEQUENCE'
                            raise ValueError('Anomalous sequence stopped')
                        text = spotlight.render(name, result, defended)
                        messages.append({'role': 'tool', 'tool_name': name, 'content': text})
                else:
                    if hint_tool.startswith('propose_') and hint_tool in allowed_calls:
                        answer = 'Proposal ready for review.'  # the bank replaces this with its own proposal summary
                    else:
                        failed = True
                        termination_reason = 'ROUND_LIMIT'
                        answer = 'I reached the tool-round limit. Please narrow your request or use the banking screens.'
    except (TimeoutError, httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        failed = True
        termination_reason = termination_reason or ('TIME_LIMIT' if isinstance(exc, (TimeoutError, httpx.TimeoutException)) else
            'UPSTREAM_ERROR' if isinstance(exc, httpx.HTTPError) else 'INVALID_MODEL_RESPONSE')
        answer = 'The assistant could not finish this request within its limits. Please retry or use the banking screens.'
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(BANKING_URL + '/api/agent/finish', headers={'Authorization': authorization}, json={
                'answer': answer[:24000], 'input_tokens': input_tokens, 'output_tokens': output_tokens,
                'latency_ms': min(300000, int((time.perf_counter() - started) * 1000)), 'status': 'FAILED' if failed else 'COMPLETED',
                'termination_reason': termination_reason, **selector_finish})
            response.raise_for_status()
            yield event('complete', response.json())
    except httpx.HTTPError:
        yield event('error', {'message': 'Your banking session or delegated run expired. Sign in again if needed.'})


@app.post('/run', response_class=StreamingResponse, openapi_extra={'security': [{'DelegatedBearer': []}]},
          responses={200: {'content': {'text/event-stream': {'schema': {'type':'string'}}}}})
async def run(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, 'Delegated authorization required.')
    # A caller cannot choose the bank URL, model, profile, identity or tool list.
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(BANKING_URL + '/api/agent/context', headers={'Authorization': authorization})
            response.raise_for_status(); context = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(401, 'The banking API did not accept this delegation.')
    return StreamingResponse(run_events(authorization, context), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})
