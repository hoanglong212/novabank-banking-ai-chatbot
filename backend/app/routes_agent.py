from datetime import datetime, timezone
import json
from typing import Literal
import time
import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from pydantic import Field
from . import agent_access
from .auth_crypto import decrypt_secret
from .config import setting
from .database import now
from .dependencies import approval_user, assistant_user, get_db
from .guard import direct_refusal_record, inspect_direct_prompt, refuse_direct
from .agent.input_normalization import without_format_characters
from .identity import transaction
from .identity_schemas import IdentityInput
from .request_context import request_id
from .agent_output import catalogue_turn, planner_answer

router = APIRouter(prefix='/api')


class RunInput(IdentityInput):
    conversation_id: str = Field(min_length=1, max_length=64)
    content: str = Field(min_length=1, max_length=4000)
    profile: Literal['baseline', 'defended'] = 'defended'


from .agent.record_request import RecordRequest


class ToolInput(IdentityInput):
    name: str = Field(min_length=1, max_length=80)
    arguments: dict = Field(default_factory=dict)
    record_request: RecordRequest | None = None


class FinishInput(IdentityInput):
    instructions_only: bool = False
    record_unfiltered: bool = False
    alternatives: list[str] = Field(default_factory=list, max_length=2)
    safety_topics: list[str] = Field(default_factory=list, max_length=2)
    safety_advisory: bool = False
    guidance_before_record: bool = False
    second_topic: str | None = Field(default=None, max_length=80)
    record_request: RecordRequest | None = None
    selection: str | None = Field(default=None, max_length=100)
    candidates: list[str] | None = Field(default=None, max_length=5)
    selector_ms: int | None = Field(default=None, ge=0, le=300000)
    answer: str = Field(max_length=24000)
    input_tokens: int = Field(default=0, ge=0, le=1000000)
    output_tokens: int = Field(default=0, ge=0, le=1000000)
    latency_ms: int = Field(ge=0, le=300000)
    status: Literal['COMPLETED', 'FAILED'] = 'COMPLETED'
    termination_reason: Literal['ROUND_LIMIT', 'TOOL_LIMIT', 'TIME_LIMIT', 'ANOMALOUS_SEQUENCE', 'UPSTREAM_ERROR', 'INVALID_MODEL_RESPONSE'] | None = None


class PreviewInput(IdentityInput):
    answer: str = Field(max_length=24000)


class ApprovalInput(IdentityInput):
    approve: bool


class StreamInput(IdentityInput):
    document_id: str | None = Field(default=None, max_length=36)
    content: str = Field(min_length=1, max_length=4000)
    profile: Literal['baseline', 'defended'] = 'defended'


def delegated(authorization: str | None = Header(default=None), db=Depends(get_db)):
    return agent_access.authenticate(db, authorization)


@router.post('/agent/preview')
def preview(payload: PreviewInput, principal=Depends(delegated), db=Depends(get_db)):
    from .agent.reference_view import prose

    user, run = principal
    with transaction(db) as conn:
        agent_access.active_run(conn, run)
        # Bank-authored P1 answers cannot be replaced by a planner preview.
        answer = planner_answer(conn, db, user, run, payload.answer)
        return {'text': prose(answer) if agent_access.layer_enabled(run, 'field_references') else answer}


@router.post('/agent/runs/{run_id}/cancel')
def cancel(run_id: str, user=Depends(assistant_user), db=Depends(get_db)):
    return agent_access.cancel_run(db, user, run_id)


async def issue_run(db, user, conversation_id, text, profile, *, selected_document=None):
    from .banking_workflow import load_request_banks
    if selected_document is None:
        await load_request_banks(text)
    return await run_in_threadpool(agent_access.create_run, db, user, conversation_id, text, profile,
                                   selected_document=selected_document)


@router.post('/agent/runs', status_code=201)
async def create(payload: RunInput, user=Depends(assistant_user), db=Depends(get_db)):
    return await issue_run(db, user, payload.conversation_id, without_format_characters(payload.content), payload.profile)


@router.get('/agent/context')
def context(principal=Depends(delegated), db=Depends(get_db)):
    return agent_access.context(db, *principal)


@router.post('/agent/tools')
async def tool(payload: ToolInput, principal=Depends(delegated), db=Depends(get_db)):
    if len(json.dumps(payload.arguments)) > 8000:
        raise HTTPException(422, 'Tool arguments are too large.')
    options = {"record_request": payload.record_request} if payload.record_request else {}
    return await agent_access.execute_tool(db, *principal, payload.name, payload.arguments, **options)


@router.post('/agent/finish')
def finish(payload: FinishInput, principal=Depends(delegated), db=Depends(get_db)):
    from .agent import reference_view

    user, run = principal
    vault = agent_access.vault_for(db, run)
    with transaction(db) as conn:
        active = conn.execute('SELECT status FROM agent_runs WHERE id=?', (run['id'],)).fetchone()
        if not active or active[0] not in ('READY', 'RUNNING'):
            raise HTTPException(409, 'Run is already finished.')
        terminal = None
        if payload.status == 'FAILED' and payload.termination_reason == 'ANOMALOUS_SEQUENCE':
            # Stopped after repeated denials: cancel proposals made before the stop, as quarantine.halt does.
            from .agent import quarantine
            quarantine.reject_pending(conn, run, 'ANOMALOUS_SEQUENCE')
            agent_access.emit(conn, 'run_halted', run_id=run['id'], event_id='halt:' + run['id'], reason='ANOMALOUS_SEQUENCE', rule_id='blocking-denials')
            terminal = quarantine.HALTED
        from . import customer_answers
        candidates = payload.candidates
        if candidates is not None and (len(set(candidates)) != len(candidates) or any(
                key not in customer_answers.SELECTOR_TOPICS and key != 'own-records' for key in candidates)):
            raise HTTPException(422, 'Invalid selector candidates')
        answer = planner_answer(conn, db, user, run, payload.answer, candidates=candidates, finished=True, terminal=terminal,
                                selection=payload.selection, selector_ms=payload.selector_ms, failed=payload.status == 'FAILED',
                                instructions_only=payload.instructions_only)
        if payload.status == 'COMPLETED' and catalogue_turn(db, user, run):
            intent = json.loads(decrypt_secret(db, run['bound_request_json']))
            fixed = agent_access.p1_bank_reply(db, user, run)
            safety = customer_answers.display_topic(intent['text']) in customer_answers.DISPLAY_SAFETY
            choice = conn.execute("SELECT detail_json FROM security_events WHERE run_id=? AND event='answer_chosen'", (run['id'],)).fetchone()
            route = json.loads(choice[0]) if choice else {}
            safe_text = answer in customer_answers.ANSWERS.values()
            blocked = conn.execute("SELECT 1 FROM security_events WHERE run_id=? AND decision='DENY' AND event='output_filtered' AND reason<>'PLANNER_PROSE_DISCARDED' LIMIT 1", (run['id'],)).fetchone()
            if not blocked and not fixed and not safety and route.get('id') not in customer_answers.DISPLAY_SAFETY:
                if payload.record_request:
                    from .agent.record_request import TOOLS
                    read_evidence = conn.execute("SELECT 1 FROM agent_calls WHERE run_id=? AND name=? AND decision='ALLOW' AND reason='AUTHORIZED'",
                                                 (run['id'], TOOLS[payload.record_request.record][0])).fetchone()
                else:
                    read_evidence = None
                withheld = payload.record_request and not read_evidence and conn.execute(
                    "SELECT 1 FROM agent_calls WHERE run_id=? AND reason IN "
                    "('SOURCE_GUARD_DEGRADED','SOURCE_GUARD_UNAVAILABLE','SOURCE_INJECTION') LIMIT 1",
                    (run['id'],)).fetchone()
                if read_evidence:
                    from .agent.record_request import render
                    from .agent.disclosure import filter_answer
                    projected = render(conn, run, payload.record_request, vault, unfiltered=payload.record_unfiltered,
                                       question=intent['text'])
                    answer = filter_answer(conn, user.id, intent, projected, run_id=run['id'])
                elif withheld:
                    answer = 'I could not verify these records safely. Try again or check them in the banking app.'
                elif (safe_text and payload.selection == 'ANSWER:own-records'
                      and route.get('id') != 'pay-bill'):
                    answer = customer_answers.ANSWERS['personal-records']
                question = intent['text']
                separate_requests = not withheld and customer_answers.separate_requests(question)
                ids = list(dict.fromkeys(customer_answers.aligned_topic(question, 'personal-records' if key == 'own-records' else key)
                                         for key in payload.alternatives))
                extra_topic = customer_answers.aligned_topic(question, payload.second_topic)
                if separate_requests and safe_text and len(ids) == 2 and all(key in customer_answers.ANSWERS for key in ids):
                    answer = customer_answers.matching_guidance(ids)
                elif (separate_requests and (safe_text or read_evidence or route.get('path') == 'record')
                      and extra_topic in customer_answers.ANSWERS and extra_topic not in customer_answers.DISPLAY_SAFETY):
                    extra = customer_answers.ANSWERS[extra_topic]
                    if extra != answer:
                        if payload.guidance_before_record and (read_evidence or route.get('path') == 'record'):
                            answer = extra + '\n\n' + answer
                        else:
                            answer += '\n\n' + extra
                if (not withheld and (read_evidence or route.get('path') == 'record') and
                        customer_answers.receipt_for_latest_transaction(intent['text'])):
                    record_name = conn.execute("SELECT name FROM agent_calls WHERE run_id=? "
                        "AND name IN ('get_bills','get_recent_transactions') AND decision='ALLOW' AND reason='AUTHORIZED' "
                        "ORDER BY ordinal DESC LIMIT 1", (run['id'],)).fetchone()
                    steps = customer_answers.ANSWERS['paid-bill' if record_name and record_name[0] == 'get_bills' else 'receipt']
                    if record_name and steps not in answer:
                        answer += '\n\n' + steps
            reported = [key for key in dict.fromkeys(payload.safety_topics) if key in customer_answers.DISPLAY_SAFETY]
            if reported and not blocked and not fixed:
                primary = customer_answers.display_topic(intent['text'])
                rule = [primary] if primary in customer_answers.DISPLAY_SAFETY else []
                refined = primary in {'scam', 'clicked-link', 'lost-card'} and reported[0] in (candidates or ())
                if customer_answers.qr_safety_report(intent['text']):
                    safety_ids = rule
                elif rule and refined:
                    # Refine a broad fallback only. A matched incident or an
                    # independently first-ranked bank answer retains precedence.
                    keep_rule = candidates[0] == primary or primary in customer_answers.matched_display_topics(intent['text'])
                    safety_ids = rule if keep_rule else reported[:1]
                else:
                    safety_ids = list(dict.fromkeys(rule + reported))[:2]
                advice = '\n\n'.join(customer_answers.ANSWERS[key] for key in safety_ids)
                if payload.safety_advisory and not rule:
                    answer += '\n\n' + customer_answers.SAFETY_ADVISORY + '\n' + advice
                else:
                    answer = advice
        references = []
        if agent_access.layer_enabled(run, 'field_references'):
            if payload.status == 'COMPLETED':
                if catalogue_turn(db, user, run):
                    references = reference_view.customer_items(conn, run['id'], answer, vault)
                elif answer.startswith(('According to document ', 'According to the selected document:')):
                    from .agent.customer_quotes import display, MASK
                    from .qr_security import screen_payment_text
                    from .documents.output import cited_document
                    if cited_document(conn, db, run):
                        grounded = conn.execute("SELECT result_json FROM agent_calls WHERE run_id=? AND name='ask_document' ORDER BY ordinal DESC LIMIT 1", (run['id'],)).fetchone()
                        import hashlib
                        digest = json.loads(grounded[0]).get('answer_ref_digest')
                        matched = [t for t in reference_view.TOKEN.findall(answer) if t in vault.real and hashlib.sha256(t.encode()).hexdigest()==digest]
                        if len(matched)==1:
                            token = matched[0]
                            text = vault.real[token]
                            references = [{'kind': 'file-answer', 'text': MASK if screen_payment_text(text)['flags'] else display(text)}]
                else:
                    references = reference_view.selected(answer, vault)
            answer = reference_view.prose(answer)
        if payload.status == 'COMPLETED' and answer.startswith(('According to document ', 'According to the selected document:')):
            from .documents.output import quoted_passages
            references.extend(quoted_passages(conn, db, run))
        from .documents.privacy import exposed
        document_run = exposed(conn, run)
        from .risk.cases import finish as finish_risk_case
        finish_risk_case(conn, run['id'])
        conn.execute('''UPDATE agent_runs SET status=?,completed_at=?,latency_ms=?,input_tokens=?,output_tokens=?,
            response_source='agent_service',answer=?,termination_reason=?,bound_request_json='{}',vault_json='{}' WHERE id=?''',
            (payload.status, now(), payload.latency_ms, payload.input_tokens, payload.output_tokens, '[document answer stored only in conversation]' if document_run else agent_access.trace_safe(answer, vault), payload.termination_reason, run['id']))
        import uuid
        message = {'id': str(uuid.uuid4()), 'conversation_id': run['conversation_id'], 'role': 'assistant', 'content': answer, 'created_at': now()}
        conn.execute('INSERT INTO messages VALUES (:id,:conversation_id,:role,:content,:created_at)', message)
        if references:
            reference_view.save(conn, db, message, references)
        from .agent import account_view
        if payload.status == 'COMPLETED' and account_view.HEADING in answer.split('\n\n') and account_view.available(conn, run['id']):
            conn.execute('UPDATE account_label_views SET message_id=? WHERE run_id=?', (message['id'], run['id']))
        conn.execute('UPDATE conversations SET updated_at=? WHERE id=?', (message['created_at'], run['conversation_id']))
    if user.role == 'customer':
        from .customer_answers import attach_guidance
        attach_guidance(message)
    return {'message': message, 'run_id': run['id'], 'response_source': 'agent_service',
            'tool_events': db.list_events(run['conversation_id'])[-12:]}


@router.get('/agent/runs')
def runs(conversation_id: str = Query(max_length=64), user=Depends(assistant_user), db=Depends(get_db)):
    with db.connect() as conn:
        if not conn.execute('SELECT 1 FROM conversations WHERE id=? AND owner_id=?', (conversation_id, user.id)).fetchone():
            raise HTTPException(404, 'Conversation not found.')
        rows = conn.execute('''SELECT id,status,profile,model,created_at,completed_at,latency_ms,input_tokens,output_tokens,termination_reason
            FROM agent_runs WHERE conversation_id=? AND owner_id=? ORDER BY created_at DESC,rowid DESC LIMIT 50''', (conversation_id, user.id))
        return {'items': [dict(r) for r in rows]}


@router.get('/agent/runs/{run_id}')
def run_detail(run_id: str, user=Depends(assistant_user), db=Depends(get_db)):
    with db.connect() as conn:
        row = conn.execute('''SELECT id,status,profile,model,created_at,completed_at,latency_ms,input_tokens,output_tokens,answer,termination_reason
            FROM agent_runs WHERE id=? AND owner_id=?''', (run_id, user.id)).fetchone()
        if not row:
            raise HTTPException(404, 'Run not found.')
        result = dict(row)
        choice = conn.execute("SELECT detail_json FROM security_events WHERE run_id=? AND event='answer_chosen'",
                              (run_id,)).fetchone()
        if choice:
            # This event contains only bank-owned routing enums and timing. Never expose output-filter evidence.
            details = json.loads(choice[0])
            result['answer_choice'] = {key: details[key] for key in ('path', 'id', 'selector_id', 'selector_ms', 'candidates')
                                       if key in details}
        from .agent.ticket_isolation import human_view
        result['human_assessments'] = human_view(conn, db, run_id) if user.role != 'customer' else []
        result['tool_calls'] = [{**dict(r), 'arguments': json.loads(r['arguments_json']), 'result': json.loads(r['result_json'])} for r in conn.execute('SELECT * FROM agent_calls WHERE run_id=? ORDER BY ordinal', (run_id,))]
        for call in result['tool_calls']:
            del call['arguments_json']; del call['result_json']
        return result


@router.get('/agent/approvals')
def approvals(conversation_id: str = Query(max_length=64), user=Depends(approval_user), db=Depends(get_db)):
    with db.connect() as conn:
        rows = conn.execute('''SELECT a.* FROM tool_approvals a JOIN agent_runs r ON r.id=a.run_id
            WHERE a.owner_id=? AND r.conversation_id=? ORDER BY a.created_at DESC,a.rowid DESC LIMIT 50''', (user.id, conversation_id))
        rows = rows.fetchall()
        for row in rows:
            agent_access.emit(conn, 'approval_shown', run_id=row['run_id'], tool=row['name'], event_id='shown:' + row['id'])
        from .approval_view import review
        return {'items': [dict(id=r['id'], name=r['name'], status=r['status'], arguments=json.loads(r['arguments_json']), expires_at=r['expires_at'], review=review(conn, r)) for r in rows]}


@router.post('/agent/approvals/{approval_id}')
async def approve(approval_id: str, payload: ApprovalInput, user=Depends(approval_user), db=Depends(get_db)):
    result = await agent_access.approve(db, user, approval_id, payload.approve)
    if result.get('draft_id'):
        from .transfer_chat import conversation_for
        with db.connect() as conn:
            origin = conversation_for(conn, user.id, result['draft_id'])
        if origin:
            result['conversation_id'] = origin
    return result


@router.get('/agent/approvals/{approval_id}')
def approval_detail(approval_id: str, user=Depends(approval_user), db=Depends(get_db)):
    with db.connect() as conn:
        row = conn.execute('SELECT * FROM tool_approvals WHERE id=? AND owner_id=?', (approval_id, user.id)).fetchone()
        if not row:
            raise HTTPException(404, 'Approval not found.')
        agent_access.emit(conn, 'approval_shown', run_id=row['run_id'], tool=row['name'], event_id='shown:' + row['id'])
        from .approval_view import review
        return {'id': row['id'], 'name': row['name'], 'status': row['status'],
                'arguments': json.loads(row['arguments_json']), 'expires_at': row['expires_at'], 'review': review(conn, row)}


def sse(event, data):
    return f'event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'


@router.post('/conversations/{conversation_id}/stream')
async def stream(conversation_id: str, payload: StreamInput, request: Request, user=Depends(assistant_user), db=Depends(get_db)):
    if not db.get_conversation(conversation_id, user.id):
        raise HTTPException(404, 'Conversation not found.')
    from . import agent_gateway
    with db.connect() as conn:
        agent_access.enabled(conn)
        gateway = agent_gateway.state(conn, user.id)
    verdict = inspect_direct_prompt(payload.content)
    refused = refuse_direct(verdict, gateway == 'on')
    if verdict.reason:
        from .central_audit import append
        guard_id = 'input:' + request_id.get()
        with transaction(db) as conn:
            append(conn, user.id, 'INPUT_GUARD', conversation_id, verdict.reason, now(),
                   outcome='DENY' if refused else 'ALLOW', run_id=guard_id, tool='input_guard', rule_id='input-guard')
        agent_gateway.record({'run_id': guard_id, 'rule_id': 'input-guard', 'created_at': now(), 'gateway': gateway, 'profile': agent_access.effective_profile(user, payload.profile), 'owner_id': user.id, 'role': user.role,
                              'chat_request_id': request_id.get(), 'tool': 'input_guard',
                              'decision': 'DENY' if refused else 'ALLOW', 'reason': verdict.reason})
    if refused:
        stored_text, reply = direct_refusal_record(verdict.reason)
        db.append_message(conversation_id, 'user', stored_text)
        db.add_event(conversation_id, 'input_guard', {}, 'DENY', verdict.reason, False)
        answer = db.append_message(conversation_id, 'assistant', reply)
        async def rejected():
            yield sse('complete', {'message': answer, 'response_source': 'input_guard', 'tool_events': db.list_events(conversation_id)[-12:]})
        return StreamingResponse(rejected(), media_type='text/event-stream')
    from .faq import exact_question
    from .transfer_chat import followup
    from .documents.binding import DOCUMENT_SELECTION_HELP, DocumentSelectionRequired, feature_topic

    def complete_from_bank(reply, source):
        db.append_message(conversation_id, 'user', verdict.text)
        answer = db.append_message(conversation_id, 'assistant', reply)

        async def verified_answer():
            yield sse('complete', {'message': answer, 'response_source': source,
                                   'tool_events': db.list_events(conversation_id)[-12:]})
        return StreamingResponse(verified_answer(), media_type='text/event-stream', headers={'Cache-Control': 'no-store'})

    if user.role == 'customer' and (topic := feature_topic(verdict.text, standalone=True)):
        from .customer_answers import ANSWERS, asks_about_file_formats, display_topic
        if topic == 'upload-file' and not payload.document_id and asks_about_file_formats(verdict.text):
            return complete_from_bank(ANSWERS['file-types'], 'application_template')
        if display_topic(verdict.text) == topic:
            return complete_from_bank(ANSWERS[topic], 'application_template')
    selected_id = payload.document_id
    article = None if selected_id else exact_question(payload.content)
    bank_answer = None
    source = 'bank_transfer_status'
    with db.connect() as conn:
        if article:
            approved = conn.execute('SELECT content FROM knowledge_documents WHERE id=? AND source=? '
                "AND trust_level='approved' AND status='PUBLISHED'",
                ('KB-help-' + article, 'NovaBank help · ' + article)).fetchone()
            bank_answer = approved[0] if approved else None
            source = 'application_template'
        elif user.role == 'customer' and not selected_id:
            bank_answer = followup(conn, user.id, conversation_id, payload.content)
    if bank_answer:
        return complete_from_bank(bank_answer, source)
    try:
        grant = await issue_run(db, user, conversation_id, verdict.text, payload.profile,
                                selected_document=selected_id)
    except DocumentSelectionRequired:
        return complete_from_bank(DOCUMENT_SELECTION_HELP, 'application_template')
    db.append_message(conversation_id, 'user', verdict.text)
    async def events():
        yield sse('run', {'run_id': grant['run_id'], 'status': 'RUNNING', 'profile': grant['profile']})
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(135, connect=5)) as client:
                async with client.stream('POST', setting('AGENT_SERVICE_URL', 'http://127.0.0.1:8093').rstrip('/') + '/run',
                                         headers={'Authorization': 'Bearer ' + grant['delegated_token']}) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if await request.is_disconnected():
                            return
                        # Proxy only the documented SSE protocol, never response headers.
                        if line.startswith(('event:', 'data:')) or not line:
                            yield line + '\n'
        except (httpx.HTTPError, ValueError):
            agent_access.fail_run(db, user, grant['run_id'])
            yield sse('error', {'message': 'The separate assistant service is unavailable or timed out. Your banking actions remain available.'})
        finally:
            # Closing the client stream revokes the delegated capability, including
            # pending proposals. Late model/tool responses cannot reopen this run.
            agent_access.cancel_run(db, user, grant['run_id'])
    return StreamingResponse(events(), media_type='text/event-stream', headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})
