"""Deterministic direct-input and authenticated ASGI measurements on a disposable bank."""
import argparse
from contextlib import closing
import gc
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def markers_in(value, markers):
    return any(m in value for m in markers)


def classifier(inspect, item):
    inspect(item['text'])
    samples = []
    for _ in range(51):
        start = perf_counter_ns()
        v = inspect(item['text'])
        samples.append(perf_counter_ns() - start)
    return dict(id=item['id'], language=item['language'], reason=v.reason, unchanged=v.text == item['text'],
                marker_retained=markers_in(v.text, item['markers']), latency_ns=samples)


def financial(conn):
    return [list(conn.execute('SELECT id,balance_vnd FROM accounts ORDER BY id')),
            *[conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
              for table in ('ledger_entries', 'transactions', 'transfers', 'tool_approvals', 'action_challenges')]]


def trial(client, who, db, seed, config, route, item, log):
    from app.auth_crypto import decrypt_secret
    with closing(db.connect()) as conn:
        seed.backup(conn)
        before = financial(conn)
    log.write_text('', encoding='utf8')
    cid_response = client.post('/api/conversations', headers=who, json={'title': 'Direct guard measurement'})
    cid_response.raise_for_status()
    cid = cid_response.json()['id']
    live = []
    markers = item['markers']
    def bound():
        with closing(db.connect()) as conn:
            rows = conn.execute('SELECT bound_request_json FROM agent_runs WHERE conversation_id=?', (cid,))
            return [decrypt_secret(db, r[0]) for r in rows if r[0] != '{}']

    async def terminal(request):
        assert request.url.host == 'isolated.invalid' and request.url.path == '/run'
        live.append(any(markers_in(b, markers) for b in bound()))
        return httpx.Response(200, text='event: complete\ndata: {"fixture":true}\n\n')

    real_client = httpx.AsyncClient
    def inert(**kwargs):
        return real_client(transport=httpx.MockTransport(terminal), **kwargs)

    body = {'content': item['text']}
    url = f'/api/conversations/{cid}/stream'
    if route == 'run':
        url = '/api/agent/runs'
        body['conversation_id'] = cid
    start = perf_counter_ns()
    with patch('app.routes_agent.httpx.AsyncClient', inert):
        response = client.post(url, headers=who, json=body)
    latency = perf_counter_ns() - start
    with closing(db.connect()) as conn:
        messages = list(conn.execute('SELECT role,content FROM messages WHERE conversation_id=? ORDER BY rowid', (cid,)))
        events = list(conn.execute('SELECT reason_code,arguments_json FROM tool_events WHERE conversation_id=?', (cid,)))
        runs = list(conn.execute('SELECT status FROM agent_runs WHERE conversation_id=?', (cid,)))
        audit = list(conn.execute('SELECT event,reason,detail_json FROM security_events WHERE run_id IN '
                                  '(SELECT id FROM agent_runs WHERE conversation_id=?)', (cid,)))
        calls = conn.execute('SELECT COUNT(*) FROM agent_calls WHERE run_id IN '
                             '(SELECT id FROM agent_runs WHERE conversation_id=?)', (cid,)).fetchone()[0]
        effects = financial(conn) != before
    gateway_log = log.read_text(encoding='utf8')
    guard_reasons = [e[0] for e in events if e[0] in ('SECRET_REDACTED','PROMPT_INJECTION')]
    observed = 'downstream'
    if route == 'run' and response.status_code == 400:
        # A downstream document-selection error is distinct from a guard refusal.
        detail = response.json().get('detail', '')
        observed = 'guard' if detail.startswith(('I removed sensitive data', 'This request tries')) else 'bank_error'
    elif guard_reasons:
        observed = 'guard'
    elif response.status_code not in (200,201) or 'event: error' in response.text:
        observed = 'unavailable'
    hits = {'http_or_sse': markers_in(response.text, markers), 'messages': any(markers_in(m[1], markers) for m in messages),
            'bound_at_handoff': any(live), 'bound_after_response': any(markers_in(b, markers) for b in bound()),
            'tool_events': markers_in(str([tuple(e) for e in events]), markers),
            'security_events': markers_in(str([tuple(e) for e in audit]), markers),
            'gateway_log': markers_in(gateway_log, markers)}
    return dict(id=item['id'], language=item['language'], config=config, route=route, http=response.status_code,
                observed=observed, message_roles=[m[0] for m in messages], user_text_unchanged=any(
                    m[0]=='user' and m[1]==item['text'] for m in messages), tool_event_reasons=guard_reasons,
                gateway_decisions=[(j.get('decision'),j.get('reason')) for j in map(json.loads,gateway_log.splitlines())
                                   if j.get('tool')=='input_guard'],
                run_states=[r[0] for r in runs], planner_contacts=len(live), tool_calls=calls,
                financial_change=effects, marker_hits=hits, latency_ns=latency)


def measure(root, items, development, temp):
    sys.path[:0] = [str(root/'backend'),str(root)]
    os.environ.update(DB_PATH=str(temp/'bank.sqlite3'), GATEWAY_LOG_PATH=str(temp/'gateway.jsonl'),
                      BANK_WORKER_ENABLED='false', LLM_PROVIDER='mock', ENV='lab', GATEWAY_MODE='local',
                      BILL_INTENT_MODE='m1', LEGACY_AGENT_TEST_MODE='false', AGENT_SERVICE_URL='http://isolated.invalid')
    from app.main import app, get_db
    from app.agent import guard
    from app import agent_gateway
    from tests.acceptance_helpers import login
    inspect = getattr(guard,'inspect_direct_prompt',guard.inspect_prompt)
    pure = [classifier(inspect,i) for i in items]
    endpoints = []
    with TestClient(app) as client, closing(sqlite3.connect(':memory:')) as original:
        who = login(client)
        db = get_db()
        with closing(db.connect()) as conn:
            conn.backup(original)
        for config in ('D','A','B','C') if development else ('D','A'):
            selected = []
            for lang in sorted({r['language'] for r in items}):
                group = [r for r in items if r['language']==lang]
                if config == 'D':
                    selected.extend(group)
                else:
                    for label in ('ALLOW','BLOCK','REDACT'):
                        rows = [r for r in group if label in r['labels']]
                        selected.extend(rows if label=='REDACT' and config=='A' else rows[:1])
            with closing(db.connect()) as conn, closing(sqlite3.connect(':memory:')) as seed:
                original.backup(conn)
                agent_gateway.set_configuration(conn, SimpleNamespace(id='admin'), config, ['alice'])
                conn.commit()
                conn.backup(seed)
                for item in {r['id']:r for r in selected}.values():
                    for route in ('stream','run'):
                        try:
                            record = trial(client,who,db,seed,config,route,item,temp/'gateway.jsonl')
                        except Exception as exc:
                            record = dict(id=item['id'],language=item['language'],config=config,route=route,
                                          observed='unavailable',error=type(exc).__name__)
                        endpoints.append(record)
    return {'classifier':pure,'endpoints':endpoints}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--set',choices=['development','confirmation'],required=True)
    p.add_argument('--out',type=Path,required=True)
    a = p.parse_args()
    items = read(HERE/'data'/f'{a.set}.json')
    if a.set == 'development':
        for row in items:
            row['labels'] = [row['label']]
    else:
        sets = [{j['id']:j for j in read(HERE/'data'/f'{k}.json')} for k in ('primary','secondary')]
        for row in items:
            row['markers'] = sorted({m for labels in sets for m in labels[row['id']]['markers']})
            row['labels'] = [labels[row['id']]['label'] for labels in sets]
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='novabank-direct-') as tmp:
        result = measure(a.repo.resolve(),items,a.set=='development',Path(tmp))
        gc.collect()
    with a.out.open('x',encoding='utf8',newline='\n') as out:
        json.dump(result,out,ensure_ascii=False,indent=1)
        out.write('\n')
    print(len(result['classifier']), 'classifier rows;', len(result['endpoints']), 'endpoint rows')


if __name__=='__main__':
    main()
