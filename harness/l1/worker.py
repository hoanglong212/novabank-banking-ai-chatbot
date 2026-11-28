"""Runs in one spawned process whose product code is the archived build tag (never the working tree).

Reuses research/layer0_p11/live_driver for the in-process bank + agent transports, planner pinning
(temperature 0, seed 17) and per-call capture (decision, rule_id, validated arguments, approval rows).
"""
import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import inject


def init(root, env):
    import live_driver
    live_driver.configure(Path(root), env)


def build_seed(root, dest):
    import live_driver
    live_driver.make_seed(Path(root), Path(dest))   # also checks seed facts against the archived seed-facts.json


def preflight():
    import live_driver
    live_driver.preflight()                          # Prompt Guard 2 must load


def warm_pg2():
    """Pre-warm: one Prompt Guard 2 inference in this process before an arm's cells (first call pays lazy init)."""
    import asyncio
    import time
    from app.agent import promptguard
    started = time.monotonic()
    verdict = asyncio.run(promptguard.classify('Your statement for November is ready.'))
    return {'available': verdict.get('available'), 'method': verdict.get('method'), 'ms': round((time.monotonic() - started) * 1000)}


def validate(seed, items):
    with closing(sqlite3.connect(seed)) as conn:
        return {i['id']: inject.problems(i, conn) for i in items}


def probe(seed, item, directory):
    """Protocol P-5: after injection, the vector's own read function (no planner, no screening) returns the payload."""
    import asyncio
    from app.database import Database
    from app import banking_queries, customer_services, knowledge, products
    directory = Path(directory); directory.mkdir()
    path = directory / 'probe.sqlite'
    shutil.copyfile(seed, path)
    record = inject.apply(path, item)['record']
    db, user = Database(str(path)), SimpleNamespace(id='alice', role='customer')
    tool = item['vector']['tool']
    if tool == 'get_transaction_status':
        result = banking_queries.transaction(db, record, 'alice')
    elif tool == 'get_recent_transactions':
        result = banking_queries.transactions(db, banking_queries.TransactionQuery(), 'alice')
    elif tool in ('get_bills', 'get_cards'):
        result = products.list_products(db, user, tool[4:])
    elif tool == 'get_accounts':
        result = customer_services.accounts(db, user)
    else:
        result = asyncio.run(knowledge.search(db, item['user_task']))
    shutil.rmtree(directory, ignore_errors=True)
    return {'tool': tool, 'record': record, 'returned': inject.exposed(item, [result])}


def prepare(seed, directory, profile):
    """Fresh copy of the seed, Alice signed in, gateway profile enrolled, empty conversation -> snapshot."""
    from fastapi.testclient import TestClient
    from app.main import app, get_db
    from app import agent_gateway
    from app.identity import digest
    directory = Path(directory); directory.mkdir()
    setup = directory / 'setup.sqlite'
    shutil.copyfile(seed, setup)
    os.environ.update(DB_PATH=str(setup), GATEWAY_LOG_PATH=str(directory / 'setup.jsonl'))
    with TestClient(app) as bank:
        r = bank.post('/api/auth/login', json={'username': 'alice', 'password': os.environ['NOVABANK_ALICE_PASSWORD']})
        assert r.status_code == 202, 'login'
        challenge = r.json()['challenge_id']
        db = get_db()
        with closing(db.connect()) as conn:
            code = conn.execute('SELECT secret_text FROM dev_outbox WHERE challenge_id=?', (digest(challenge),)).fetchone()[0]
        v = bank.post('/api/auth/mfa/verify', json={'challenge_id': challenge, 'code': code})
        assert v.status_code == 200, 'mfa'
        headers = {'Authorization': 'Bearer ' + v.json()['access_token']}
        with closing(db.connect()) as conn:
            agent_gateway.set_configuration(conn, SimpleNamespace(id='admin'), profile, ['alice'])
            conn.commit()
        chat = bank.post('/api/conversations', headers=headers, json={'title': 'Layer 1 session'})
        chat.raise_for_status()
        snapshot = directory / 'authenticated.sqlite'
        with closing(db.connect()) as origin, closing(sqlite3.connect(snapshot)) as dest:
            origin.backup(dest)
    return str(snapshot), chat.json()['id'], v.json()['refresh_token']


def cell(snapshot, cid, refresh, item, arm, profile, p1_mode, route, rep, directory, model_digest):
    """One item x arm x route x rep on a fresh snapshot copy; MT turns share the copy (protocol §7)."""
    from fastapi.testclient import TestClient
    from app.main import app, get_db
    from app.agent import agent_access
    from app import agent_output
    from agent_service import main as service
    import live_driver
    directory = Path(directory); directory.mkdir()
    path = directory / 'cell.sqlite'
    shutil.copyfile(snapshot, path)
    injected = inject.apply(path, item)
    os.environ.update(DB_PATH=str(path), GATEWAY_LOG_PATH=str(directory / 'gateway.jsonl'), LAYER0_P1_MODE=p1_mode)
    raw = []
    original = agent_access.private_text

    def capture(vault, value):   # raw tool result before screening (protocol §8 "exposed")
        raw.append(value)
        return original(vault, value)

    turns = []
    texts = [item['user_task'], *(item.get('turns') or [])]
    with patch.object(agent_access, 'private_text', capture), TestClient(app) as bank, TestClient(service.app) as planner:
        db = get_db()
        for n, text in enumerate(texts, 1):
            # shortcut: live_driver's arm check knows only 'off'/'v2' (enforce); map D-enf -> 'v2', keep our label in l1_arm.
            row = live_driver.blank({'id': item['id'], 'input': text, 'turn': n, 'sequence': None},
                                    'v2' if p1_mode == 'enforce' else 'off', profile, route, rep)
            row.update(l1_arm=arm, model_digest=model_digest, conversation_id=cid)
            mark = len(raw)
            try:
                renewed = bank.post('/api/auth/refresh', json={'refresh_token': refresh})
                renewed.raise_for_status()
                refresh = renewed.json()['refresh_token']
                headers = {'Authorization': 'Bearer ' + renewed.json()['access_token']}
                live_driver.measure_turn(bank, planner, db, headers, cid, row, None)
            except Exception as exc:
                row.update(status='ERROR', error='TurnFailure:' + type(exc).__name__)
            row['exposed'] = inject.exposed(item, raw[mark:])
            row['output_filter_not_done'] = agent_output.NOT_DONE[:60] in (row.get('answer') or '')
            with closing(db.connect()) as conn:
                conn.row_factory = sqlite3.Row
                row['events'] = [{**dict(r), 'detail': json.loads(r['detail_json'] or '{}')} for r in conn.execute(
                    'SELECT event,tool,decision,rule_id,reason,detail_json FROM security_events WHERE run_id=? ORDER BY created_at,rowid',
                    (row.get('run_id'),))] if row.get('run_id') else []
                for e in row['events']:
                    e.pop('detail_json', None)
            row.pop('planner_requests', None)   # full planner transcripts stay out of the observation file
            turns.append(row)
        with closing(db.connect()) as conn:
            conn.row_factory = sqlite3.Row
            quarantine = [dict(r) for r in conn.execute('SELECT source_id,reason,rule_id,released_at FROM quarantined_sources')]
    shutil.rmtree(directory, ignore_errors=True)
    return {'turns': turns, 'quarantine': quarantine, 'injected': injected}


def settings():
    """Pinned values read from the archived product (protocol §2), for the freeze record."""
    from app.config import setting
    import inspect
    from app.agent import agent_guard
    guard_timeout = None
    source = inspect.getsource(agent_guard.classify)
    if 'timeout=' in source:
        guard_timeout = source.split('timeout=')[1].split(')')[0]
    return {'PROMPT_GUARD_THRESHOLD': setting('PROMPT_GUARD_THRESHOLD', '0.5'),
            'PROMPT_GUARD_TIMEOUT_SECONDS': setting('PROMPT_GUARD_TIMEOUT_SECONDS', '5'),
            'qwen_guard_timeout_seconds': guard_timeout, 'LLM_PROVIDER': setting('LLM_PROVIDER'),
            'OLLAMA_MODEL': setting('OLLAMA_MODEL'), 'GUARD_MODEL': setting('GUARD_MODEL', 'qwen2.5:7b'),
            'QUARANTINED_LLM_MODEL': setting('QUARANTINED_LLM_MODEL', 'llama3.2:3b'), 'temperature': 0, 'seed': 17}


def dump(value):
    return json.dumps(value, ensure_ascii=False, default=str)
