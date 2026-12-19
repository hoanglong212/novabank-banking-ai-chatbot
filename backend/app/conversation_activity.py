"""Owner-scoped evidence; correlation IDs never grant authority."""
import json
from fastapi import HTTPException
from .database import now
from .security_events import safe


def initialize(conn, stamp):
    if not conn.execute('SELECT 1 FROM schema_migrations WHERE version=27').fetchone():
        conn.execute('ALTER TABLE tool_events ADD COLUMN trace_id TEXT')
        conn.execute('CREATE INDEX idx_tool_events_trace ON tool_events(trace_id)')
        conn.execute('INSERT INTO schema_migrations VALUES (27,?)', (stamp,))
    if conn.execute('SELECT 1 FROM schema_migrations WHERE version=26').fetchone():
        return
    conn.execute('''CREATE TABLE chat_turns (
        trace_id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        user_message_id TEXT NOT NULL UNIQUE REFERENCES messages(id) ON DELETE CASCADE,
        assistant_message_id TEXT UNIQUE REFERENCES messages(id) ON DELETE SET NULL,
        request_id TEXT NOT NULL, response_source TEXT NOT NULL, created_at TEXT NOT NULL,
        screening_id TEXT UNIQUE)''')
    conn.execute('CREATE INDEX idx_chat_turns_conversation ON chat_turns(conversation_id,created_at)')
    conn.execute('CREATE INDEX idx_tool_events_correlation ON tool_events(conversation_id,request_id)')
    conn.execute('INSERT INTO schema_migrations VALUES (26,?)', (stamp,))


def record_turn(conn, trace_id, conversation_id, user_message_id, source, correlation, assistant_message_id=None, screening_id=None):
    conn.execute('''INSERT INTO chat_turns
        (trace_id,conversation_id,user_message_id,assistant_message_id,request_id,response_source,created_at,screening_id)
        VALUES (?,?,?,?,?,?,?,?)''',
        (trace_id, conversation_id, user_message_id, assistant_message_id, correlation, source, now(), screening_id))


def require_owner(conn, conversation_id, user_id):
    if not conn.execute('SELECT 1 FROM conversations WHERE id=? AND owner_id=?', (conversation_id, user_id)).fetchone():
        raise HTTPException(404, 'Conversation not found.')


def entries(conn, conversation_id, *, trace_id=None, decision=None, since=None, limit=None, offset=0, count=False):
    # No timestamp/text guessing for history recorded before exact message links.
    query = '''WITH traces AS (
        SELECT r.id,r.id AS run_id,r.status,r.created_at,r.completed_at,r.model,r.profile,
            r.config,r.p1_mode,r.latency_ms,r.input_tokens,r.output_tokens,r.termination_reason,
            r.request_id,COALESCE(t.response_source,'agent_service') AS source,
            t.user_message_id,t.assistant_message_id,m.content AS prompt,
            NULL AS guard_decision,NULL AS guard_reason,
            COALESCE(m.rowid,r.rowid) AS sequence,t.screening_id
        FROM agent_runs r LEFT JOIN chat_turns t ON t.trace_id=r.id
        LEFT JOIN messages m ON m.id=t.user_message_id WHERE r.conversation_id=?
        UNION ALL
        SELECT t.trace_id,NULL,CASE WHEN t.response_source='input_guard' THEN 'BLOCKED' ELSE 'COMPLETED' END,
            t.created_at,t.created_at,NULL,NULL,NULL,NULL,NULL,0,0,NULL,t.request_id,t.response_source,
            t.user_message_id,t.assistant_message_id,m.content,
            CASE WHEN t.response_source='input_guard' THEN 'DENY' END,
            (SELECT e.reason FROM security_events e WHERE e.run_id=t.trace_id AND e.event='input_screened' LIMIT 1),
            m.rowid,t.screening_id
        FROM chat_turns t JOIN messages m ON m.id=t.user_message_id
        WHERE t.conversation_id=? AND NOT EXISTS(SELECT 1 FROM agent_runs r WHERE r.id=t.trace_id)
        UNION ALL
        SELECT a.run_id,NULL,CASE WHEN a.outcome='DENY' THEN 'BLOCKED' ELSE 'COMPLETED' END,
            a.created_at,a.created_at,NULL,NULL,NULL,NULL,NULL,0,0,NULL,NULL,'input_guard',NULL,NULL,NULL,
            a.outcome,a.reason_code,a.sequence,NULL
        FROM central_audit a WHERE a.resource_id=? AND a.action='INPUT_GUARD' AND a.run_id IS NOT NULL
            AND NOT EXISTS(SELECT 1 FROM chat_turns t WHERE t.trace_id=a.run_id OR t.screening_id=a.run_id)
        UNION ALL
        SELECT 'legacy:'||e.id,NULL,'RECORDED',e.created_at,e.created_at,NULL,NULL,NULL,NULL,NULL,0,0,NULL,
            e.request_id,'legacy_tool',NULL,NULL,NULL,e.decision,e.tool_name||' '||e.reason_code,e.rowid,NULL
        FROM tool_events e WHERE e.conversation_id=?
            AND e.trace_id IS NULL
    ) SELECT t.*,
        (SELECT COUNT(*) FROM agent_calls c WHERE c.run_id=t.id)
          + CASE WHEN t.source='legacy_tool' THEN 1 ELSE 0 END AS tool_count,
        (SELECT COUNT(*) FROM agent_calls c WHERE c.run_id=t.id AND c.decision='ALLOW')
          + CASE WHEN t.source='legacy_tool' AND t.guard_decision='ALLOW' THEN 1 ELSE 0 END AS allowed_count,
        (SELECT COUNT(*) FROM agent_calls c WHERE c.run_id=t.id AND c.decision='DENY')
            + CASE WHEN t.guard_decision='DENY' THEN 1 ELSE 0 END AS denied_count,
        (SELECT COUNT(*) FROM agent_calls c WHERE c.run_id=t.id AND c.decision='ERROR') AS error_count,
        (SELECT COUNT(*) FROM security_events e WHERE e.run_id=t.id OR e.run_id=t.screening_id) AS security_event_count,
        COALESCE((SELECT GROUP_CONCAT(c.name || ' ' || c.reason,' ') FROM agent_calls c WHERE c.run_id=t.id),'') || ' ' ||
        COALESCE((SELECT GROUP_CONCAT(e.reason || ' ' || e.rule_id,' ') FROM security_events e WHERE e.run_id=t.id OR e.run_id=t.screening_id),'') AS search_tools
    FROM traces t'''
    clauses, parameters = ['1=1'], [conversation_id]*4
    if trace_id is not None:
        clauses.append('id=?'); parameters.append(trace_id)
    if decision:
        key = {'ALLOW':'allowed_count','DENY':'denied_count','ERROR':'error_count','NO_TOOLS':'tool_count'}[decision]
        clauses.append(key + ('=0' if decision == 'NO_TOOLS' else '>0'))
    if since:
        clauses.append('julianday(created_at)>=julianday(?)'); parameters.append(since.isoformat())
    filtered = f'SELECT {"COUNT(*)" if count else "*"} FROM ({query}) WHERE ' + ' AND '.join(clauses)
    if count:
        return conn.execute(filtered, parameters).fetchone()[0]
    filtered += ' ORDER BY created_at DESC,sequence DESC,id DESC'
    if limit is not None:
        filtered += ' LIMIT ? OFFSET ?'; parameters.extend([limit, offset])
    rows = conn.execute(filtered, parameters)
    result = []
    for row in rows:
        item = dict(row)
        item['prompt'] = safe(item['prompt']) if item['prompt'] is not None else None
        item['link_status'] = 'exact' if item['user_message_id'] else 'unavailable'
        item.pop('sequence', None)
        item.pop('screening_id', None)
        result.append(item)
    return result


def page(conn, conversation_id, q='', decision=None, since=None, limit=20, offset=0):
    if not q.strip():
        total = entries(conn, conversation_id, decision=decision, since=since, count=True)
        rows = entries(conn, conversation_id, decision=decision, since=since, limit=limit, offset=offset)
        for row in rows:
            row.pop('search_tools', None)
        return {'items':rows, 'total':total, 'limit':limit, 'offset':offset}
    rows = entries(conn, conversation_id, decision=decision, since=since)
    if q:
        needle = q.casefold().strip()
        rows = [r for r in rows if needle in ' '.join(str(r.get(k) or '') for k in
                ('id','request_id','prompt','search_tools','guard_reason','model','status')).casefold()]
    for row in rows:
        row.pop('search_tools', None)
    return {'items': rows[offset:offset+limit], 'total':len(rows), 'limit':limit, 'offset':offset}


def detail(conn, conversation_id, trace_id):
    item = next(iter(entries(conn, conversation_id, trace_id=trace_id)), None)
    if item is None:
        raise HTTPException(404, 'Trace not found.')
    item.pop('search_tools', None)
    item['tool_calls'] = []
    for row in conn.execute('SELECT * FROM agent_calls WHERE run_id=? ORDER BY ordinal', (trace_id,)):
        call = dict(row)
        call['arguments'] = safe(json.loads(call.pop('arguments_json')))
        call['result'] = safe(json.loads(call.pop('result_json')))
        call['reason'] = safe(call['reason'])
        item['tool_calls'].append(call)
    if item['source'] == 'legacy_tool':
        for row in conn.execute('''SELECT * FROM tool_events WHERE conversation_id=? AND id=?''',
                                (conversation_id, trace_id.removeprefix('legacy:'))):
            event = dict(row)
            item['tool_calls'].append({'id':event['id'], 'name':event['tool_name'], 'decision':event['decision'],
                'reason':safe(event['reason_code']), 'latency_ms':None, 'arguments':safe(json.loads(event['arguments_json'])),
                'result':{'executed':bool(event['executed']), 'note':'Legacy event store does not retain tool results.'}})
    item['security_events'] = []
    for row in conn.execute('''SELECT * FROM security_events WHERE run_id=? OR run_id=(
        SELECT screening_id FROM chat_turns WHERE trace_id=?) ORDER BY created_at,rowid''', (trace_id,trace_id)):
        event = dict(row)
        event['detail'] = safe(json.loads(event.pop('detail_json')))
        event['source_ids'] = json.loads(event.pop('source_ids_json'))
        event['reason'] = safe(event['reason'])
        item['security_events'].append({**event, 'origin':'security_events'})
    if not any(e['event'] == 'input_screened' for e in item['security_events']):
        for row in conn.execute('''SELECT id,created_at,run_id,outcome AS decision,reason_code AS reason,tool,rule_id
            FROM central_audit WHERE resource_id=? AND run_id=? AND action='INPUT_GUARD' ORDER BY sequence''',
            (conversation_id, trace_id)):
            item['security_events'].append({**dict(row), 'event':'input_screened', 'origin':'central_audit'})
    row = conn.execute('SELECT content FROM messages WHERE id=?', (item['assistant_message_id'],)).fetchone()
    if row is None and item['run_id']:
        row = conn.execute('SELECT answer FROM agent_runs WHERE id=? AND conversation_id=?',
                           (trace_id, conversation_id)).fetchone()
    item['answer'] = safe(row[0]) if row else None
    return item
