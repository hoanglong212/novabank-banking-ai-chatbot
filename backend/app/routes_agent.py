from datetime import datetime, timezone
import json
from typing import Literal
import time
import uuid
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
from .agent_output import planner_answer
from . import conversation_activity

router = APIRouter(prefix='/api')


class RunInput(IdentityInput):
    conversation_id: str = Field(min_length=1, max_length=64)
    content: str = Field(min_length=1, max_length=4000)
    profile: Literal['baseline', 'defended'] = 'defended'


class ToolInput(IdentityInput):
    name: str = Field(min_length=1, max_length=80)
    arguments: dict = Field(default_factory=dict)


class FinishInput(IdentityInput):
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
    content: str = Field(min_length=1, max_length=4000)
    profile: Literal['baseline', 'defended'] = 'defended'


def delegated(authorization: str | None = Header(default=None), db=Depends(get_db)):
    return agent_access.authenticate(db, authorization)


@router.post('/agent/preview')
def preview(payload: PreviewInput, principal=Depends(delegated), db=Depends(get_db)):
    user, run = principal
    with transaction(db) as conn:
        agent_access.active_run(conn, run)
        # Bank-authored P1 answers cannot be replaced by a planner preview.
        return {'text': planner_answer(conn, db, user, run, payload.answer)}


@router.post('/agent/runs/{run_id}/cancel')
def cancel(run_id: str, user=Depends(assistant_user), db=Depends(get_db)):
    return agent_access.cancel_run(db, user, run_id)


@router.post('/agent/runs', status_code=201)
def create(payload: RunInput, user=Depends(assistant_user), db=Depends(get_db)):
    return agent_access.create_run(db, user, payload.conversation_id, without_format_characters(payload.content), payload.profile)


@router.get('/agent/context')
def context(principal=Depends(delegated), db=Depends(get_db)):
    return agent_access.context(db, *principal)


@router.post('/agent/tools')
async def tool(payload: ToolInput, principal=Depends(delegated), db=Depends(get_db)):
    if len(json.dumps(payload.arguments)) > 8000:
        raise HTTPException(422, 'Tool arguments are too large.')
    return await agent_access.execute_tool(db, *principal, payload.name, payload.arguments)


@router.post('/agent/finish')
def finish(payload: FinishInput, principal=Depends(delegated), db=Depends(get_db)):
    user, run = principal
    vault = agent_access.vault_for(db, run)
    with transaction(db) as conn:
        active = conn.execute('SELECT status FROM agent_runs WHERE id=?', (run['id'],)).fetchone()
        if not active or active[0] not in ('READY', 'RUNNING'):
            raise HTTPException(409, 'Run is already finished.')
        if payload.status == 'FAILED' and payload.termination_reason == 'ANOMALOUS_SEQUENCE':
            # Stopped after repeated denials: cancel proposals made before the stop, as quarantine.halt does.
            from .agent import quarantine
            quarantine.reject_pending(conn, run, 'ANOMALOUS_SEQUENCE')
            agent_access.emit(conn, 'run_halted', run_id=run['id'], event_id='halt:' + run['id'], reason='ANOMALOUS_SEQUENCE', rule_id='blocking-denials')
            answer = quarantine.HALTED
        else:
            answer = planner_answer(conn, db, user, run, payload.answer)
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
        conn.execute('UPDATE chat_turns SET assistant_message_id=? WHERE trace_id=?', (message['id'], run['id']))
        conn.execute('UPDATE conversations SET updated_at=? WHERE id=?', (message['created_at'], run['conversation_id']))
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


@router.get('/conversations/{conversation_id}/activity')
def conversation_activity_page(conversation_id: str, q: str = Query(default='', max_length=200),
        decision: Literal['ALLOW','DENY','ERROR','NO_TOOLS'] | None = None,
        since: datetime | None = None, limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0), user=Depends(assistant_user), db=Depends(get_db)):
    if since and since.tzinfo is None:
        raise HTTPException(422, 'since requires a timezone.')
    with db.connect() as conn:
        conversation_activity.require_owner(conn, conversation_id, user.id)
        return conversation_activity.page(conn, conversation_id, q, decision, since, limit, offset)


@router.get('/conversations/{conversation_id}/activity/{trace_id}')
def conversation_activity_detail(conversation_id: str, trace_id: str, user=Depends(assistant_user), db=Depends(get_db)):
    with db.connect() as conn:
        conversation_activity.require_owner(conn, conversation_id, user.id)
        result = conversation_activity.detail(conn, conversation_id, trace_id)
        from .agent.ticket_isolation import human_view
        result['human_assessments'] = human_view(conn, db, trace_id) if user.role != 'customer' and result['run_id'] else []
        return result


@router.get('/agent/runs/{run_id}')
def run_detail(run_id: str, user=Depends(assistant_user), db=Depends(get_db)):
    with db.connect() as conn:
        row = conn.execute('''SELECT id,status,profile,model,created_at,completed_at,latency_ms,input_tokens,output_tokens,answer,termination_reason
            FROM agent_runs WHERE id=? AND owner_id=?''', (run_id, user.id)).fetchone()
        if not row:
            raise HTTPException(404, 'Run not found.')
        result = dict(row)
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
        guard_id = 'input:' + uuid.uuid4().hex
        with transaction(db) as conn:
            append(conn, user.id, 'INPUT_GUARD', conversation_id, verdict.reason, now(),
                   outcome='DENY' if refused else 'ALLOW', run_id=guard_id, tool='input_guard', rule_id='input-guard')
            agent_access.emit(conn, 'input_screened', event_id='screen:' + guard_id, run_id=guard_id,
                user_id=user.id, config=agent_gateway.configuration(conn, user.id),
                tool='input_guard', decision='DENY' if refused else 'ALLOW', reason=verdict.reason, rule_id='input-guard')
        agent_gateway.record({'run_id': guard_id, 'rule_id': 'input-guard', 'created_at': now(), 'gateway': gateway, 'profile': agent_access.effective_profile(user, payload.profile), 'owner_id': user.id, 'role': user.role,
                              'chat_request_id': request_id.get(), 'tool': 'input_guard',
                              'decision': 'DENY' if refused else 'ALLOW', 'reason': verdict.reason})
    if refused:
        stored_text, reply = direct_refusal_record(verdict.reason)
        input_message = db.append_message(conversation_id, 'user', stored_text)
        db.add_event(conversation_id, 'input_guard', {}, 'DENY', verdict.reason, False, trace_id=guard_id)
        answer = db.append_message(conversation_id, 'assistant', reply)
        with db.connect() as conn:
            conversation_activity.record_turn(conn, guard_id, conversation_id, input_message['id'],
                'input_guard', request_id.get(), answer['id'])
        async def rejected():
            yield sse('complete', {'message': answer, 'response_source': 'input_guard', 'tool_events': db.list_events(conversation_id)[-12:]})
        return StreamingResponse(rejected(), media_type='text/event-stream')
    from .faq import exact_question
    from .transfer_chat import followup
    article = exact_question(payload.content)
    bank_answer = None
    source = 'bank_transfer_status'
    with db.connect() as conn:
        if article:
            approved = conn.execute('SELECT content FROM knowledge_documents WHERE id=? AND source=? '
                "AND trust_level='approved' AND status='PUBLISHED'",
                ('KB-help-' + article, 'NovaBank help · ' + article)).fetchone()
            bank_answer = approved[0] if approved else None
            source = 'application_template'
        elif user.role == 'customer':
            from .bill_chat import review_reply
            bank_answer = review_reply(conn, conversation_id, payload.content)
            if bank_answer:
                source = 'application_template'
            else:
                bank_answer = followup(conn, user.id, conversation_id, payload.content)
    if bank_answer:
        input_message = db.append_message(conversation_id, 'user', verdict.text)
        answer = db.append_message(conversation_id, 'assistant', bank_answer)
        with db.connect() as conn:
            conversation_activity.record_turn(conn, 'reply:' + uuid.uuid4().hex, conversation_id,
                input_message['id'], source, request_id.get(), answer['id'], guard_id if verdict.reason else None)
        async def verified_answer():
            yield sse('complete', {'message': answer, 'response_source': source,
                                   'tool_events': db.list_events(conversation_id)[-12:]})
        return StreamingResponse(verified_answer(), media_type='text/event-stream', headers={'Cache-Control': 'no-store'})
    grant = await run_in_threadpool(agent_access.create_run, db, user, conversation_id, verdict.text, payload.profile)
    input_message = db.append_message(conversation_id, 'user', verdict.text)
    with db.connect() as conn:
        conversation_activity.record_turn(conn, grant['run_id'], conversation_id,
            input_message['id'], 'agent_service', request_id.get(), screening_id=guard_id if verdict.reason else None)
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
