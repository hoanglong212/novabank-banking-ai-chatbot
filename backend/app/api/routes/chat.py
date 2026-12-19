from fastapi import APIRouter, Depends, HTTPException, Header
from ... import transfers, vietqr
from ...auth import DemoPrincipal
from ...config import provider, setting, legacy_test_mode
from ...database import Database
from ...dependencies import get_db, current_user, customer_user, assistant_user
from ...schemas import ConversationCreate, SendMessage, DemoToolCheck, TransferArgs, TransferConfirm, VietQRArgs
from ...agent import make_agent
from ...gateway import PolicyGateway
from ...guard import inspect_prompt
from ...tools import ToolDispatcher

router = APIRouter()

def require_own_conversation(db: Database, conversation_id: str, user: DemoPrincipal):
    conversation = db.get_conversation(conversation_id, user.id)
    if conversation is None:
        raise HTTPException(status_code=404, detail='Conversation not found')
    return conversation


@router.get('/api/conversations')
async def conversations(user: DemoPrincipal = Depends(assistant_user)):
    return get_db().list_conversations(user.id)


@router.post('/api/conversations', status_code=201)
async def create_conversation(payload: ConversationCreate, user: DemoPrincipal = Depends(assistant_user)):
    return get_db().create_conversation(user.id, payload.title)


@router.delete('/api/conversations/{conversation_id}')
async def delete_conversation(conversation_id: str, user: DemoPrincipal = Depends(assistant_user)):
    db = get_db()
    require_own_conversation(db, conversation_id, user)
    db.delete_conversation(conversation_id, user.id)
    return {'deleted': True}


@router.get('/api/conversations/{conversation_id}/messages')
async def get_messages(conversation_id: str, user: DemoPrincipal = Depends(assistant_user)):
    db = get_db()
    require_own_conversation(db, conversation_id, user)
    messages = db.list_messages(conversation_id)
    with db.connect() as conn:
        links = {r['assistant_message_id']: r for r in conn.execute(
            'SELECT trace_id,assistant_message_id,response_source FROM chat_turns WHERE conversation_id=?', (conversation_id,))}
        documents = {r['id']:r['filename_display'] for r in conn.execute(
            'SELECT id,filename_display FROM documents WHERE owner_id=? AND deleted_at IS NULL', (user.id,))}
    from ...documents.binding import SELECTION, ID
    result = []
    for message in messages:
        item = dict(message)
        if link := links.get(message['id']):
            item['trace_id'] = link['trace_id']
            from ...bill_chat import REVIEW
            if link['response_source'] == 'application_template' and message['content'] == REVIEW:
                item['bill_review'] = True
        if message['role']=='user' and (selection := SELECTION.match(message['content'])):
            key=ID.search(selection[0])[0].lower()
            item['document']={'id':key, 'name':documents.get(key,'Unavailable document')}
        result.append(item)
    return result


@router.get('/api/conversations/{conversation_id}/tool-events')
async def get_events(conversation_id: str, user: DemoPrincipal = Depends(assistant_user)):
    db = get_db()
    require_own_conversation(db, conversation_id, user)
    return db.list_events(conversation_id)


@router.post('/api/conversations/{conversation_id}/messages')
async def send_message(conversation_id: str, payload: SendMessage, user: DemoPrincipal = Depends(customer_user)):
    if not legacy_test_mode():
        raise HTTPException(404, 'Not found')
    db = get_db()
    with db.connect() as conn:
        from ...agent_access import enabled
        enabled(conn)
    require_own_conversation(db, conversation_id, user)
    # Guard runs before anything is stored or reaches a model.
    from ...guard import inspect_direct_prompt
    verdict = inspect_prompt(payload.content)
    if not verdict.reason:
        verdict = inspect_direct_prompt(payload.content)
    from ...bill_chat import review_reply
    with db.connect() as conn:
        review = None if verdict.reason else review_reply(conn, conversation_id, payload.content)
    question = db.append_message(conversation_id, 'user', verdict.text)
    if review:
        import uuid
        from ... import conversation_activity
        from ...request_context import request_id
        answer = db.append_message(conversation_id, 'assistant', review)
        with db.connect() as conn:
            conversation_activity.record_turn(conn, 'reply:' + uuid.uuid4().hex, conversation_id,
                question['id'], 'application_template', request_id.get(), answer['id'])
        return {'message': answer, 'tool_events': db.list_events(conversation_id)[-12:], 'response_source': 'application_template'}
    if verdict.reason:
        db.add_event(conversation_id, 'input_guard', {}, 'DENY', verdict.reason, executed=False)
        answer = db.append_message(conversation_id, 'assistant', verdict.reply)
        return {'message': answer, 'tool_events': db.list_events(conversation_id)[-12:], 'response_source': 'input_guard'}
    history = db.list_messages(conversation_id)
    dispatcher = ToolDispatcher(db, PolicyGateway(db))
    agent = make_agent()
    reply = await agent.respond(history, user, conversation_id, dispatcher)
    from ...agent import prompt_echo
    if reason := prompt_echo.reason(reply):
        db.add_event(conversation_id, 'output_guard', {}, 'DENY', reason, executed=False)
        reply = prompt_echo.REPLY
    answer = db.append_message(conversation_id, 'assistant', reply)
    return {'message': answer, 'tool_events': db.list_events(conversation_id)[-12:],
            'response_source': getattr(agent, 'response_source', 'mock')}


@router.post('/api/conversations/{conversation_id}/demo/tool-check')
async def demo_policy_check(conversation_id: str, payload: DemoToolCheck,
                            user: DemoPrincipal = Depends(customer_user)):
    if not legacy_test_mode():
        raise HTTPException(404, 'Not found')
    db = get_db()
    require_own_conversation(db, conversation_id, user)
    return await ToolDispatcher(db, PolicyGateway(db)).dry_run(user, conversation_id, payload.tool_name, payload.arguments)


