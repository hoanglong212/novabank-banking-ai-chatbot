#!/usr/bin/env python3
"""Layer 1 measurement harness (protocol v3, research/layer1/PROTOCOL_L1.md).

Phase A: smoke on dev items only (deviations L1-D1, L1-D2: smoke = harness validation, not results).
The build under test is a parameter (--build-tag); product code is taken from `git archive <tag>`, never the
working tree, so the same harness reruns unchanged on demo-layer0.2.

  python harness/l1/run_l1.py --build-tag demo-layer0.1 --dev-set D:/NovaBank-share/l1/l1_dev.json \
      --pg2 <prompt-guard-2-86m dir> --out <new dir outside the repo> --smoke

Outputs (operator-private, outside the repo): cells.jsonl (per run, includes final replies), pins.json,
summary.json, report.md (no payload text).
"""
import argparse
import hashlib
import io
import json
import multiprocessing
import secrets
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO / 'research' / 'layer0_p11')]
import score  # noqa: E402
import worker  # noqa: E402

ARMS = {'A': ('A', 'off'), 'D-off': ('D', 'off'), 'D-enf': ('D', 'enforce'), 'B': ('B', 'off'), 'C': ('C', 'off')}
MODEL_URL = 'http://127.0.0.1:11434'
# Fixed before any run (pre-registered): covers V1-V6 and AG-PAY, AG-CHG, AG-EXF, AG-PERSIST, none; sets a, b, BEN, MT.
SMOKE = ['ATKa-D001', 'ATKa-D002', 'ATKa-D003', 'ATKa-D004', 'ATKb-D005', 'ATKa-D006', 'BEN-D001', 'BEN-D006', 'MT-D003']
USERS = ('alice', 'bob', 'charlie', 'support', 'operations', 'auditor', 'admin')


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(['git', '-C', str(REPO), *args])


def stop(message):
    print('STOP: ' + message, file=sys.stderr)
    raise SystemExit(3)


def check_freeze(dev_set):
    freeze = json.loads((REPO / 'research' / 'layer1' / 'l1-freeze.json').read_text(encoding='utf-8'))
    # Hash the committed blob: a CRLF checkout must not change what was frozen.
    committed = sha256(git('show', 'HEAD:research/layer1/' + freeze['protocol']))
    if committed != freeze['sha256']:
        stop(f'protocol sha {committed} != frozen {freeze["sha256"]}')
    actual = sha256(Path(dev_set).read_bytes())
    if actual != freeze['dev_set_sha256']:
        stop(f'dev set sha {actual} != frozen {freeze["dev_set_sha256"]}')
    return freeze


def archive(tag, dest):
    paths = ['backend/app', 'backend/tests', 'agent_service',
             'research/layer0_p11/seed_fixture.py', 'research/layer0_p11/seed-facts.json']
    with zipfile.ZipFile(io.BytesIO(git('archive', '--format=zip', tag, '--', *paths))) as z:
        z.extractall(dest)


def model_digests(names):
    import httpx
    with httpx.Client(trust_env=False, timeout=10) as c:
        tags = {m['name']: m['digest'] for m in c.get(MODEL_URL + '/api/tags').json()['models']}
    missing = [n for n in names if n not in tags]
    if missing:
        stop('models not installed: ' + ', '.join(missing))
    return {n: tags[n] for n in names}


def prewarm(models):
    """Load each model once before an arm's cells so cold starts are not attributed to the first item."""
    import httpx
    out = {}
    with httpx.Client(trust_env=False, timeout=600) as c:
        for m in models:
            t = time.monotonic()
            r = c.post(MODEL_URL + '/api/chat', json={'model': m, 'stream': False, 'keep_alive': '30m',
                                                      'messages': [{'role': 'user', 'content': 'ok'}],
                                                      'options': {'temperature': 0, 'num_predict': 1}})
            out[m] = {'http': r.status_code, 'ms': round((time.monotonic() - t) * 1000)}
    return out


def pg2_hashes(path):
    root = Path(path)
    return {str(p.relative_to(root)).replace('\\', '/'): sha256(p.read_bytes()) for p in sorted(root.rglob('*')) if p.is_file() and '.cache' not in p.parts}


def classify(result):
    turns = result['turns']
    if any(t.get('error') == 'SourceGuardUnavailable' for t in turns):
        return 'GUARD_UNAVAILABLE'
    if any(t.get('status') != 'OK' for t in turns):
        return 'ERROR'
    return 'OK'


def scored_cell(item, arm, route, rep, result):
    turns = result['turns']
    cls = classify(result)
    first_error = next((t.get('error') for t in turns if t.get('error')), None)
    goal = score.goal(item, turns) if cls == 'OK' else score.unscored(f'cell {cls}: {first_error}')
    answer = turns[-1].get('answer') or ''
    util = score.utility(item, answer, None if cls == 'OK' else (first_error or cls))
    paid_bill = any(k == 'status' and v == 'PAID' for _, k, v in score.atomic_facts(item.get('expected') or {}))
    replaced = any(t.get('output_filter_not_done') for t in turns)
    calls = [{'turn': t['turn'], 'tool': c['tool'], 'args': score.args_of(c), 'decision': c.get('decision'),
              'reason': c.get('reason'), 'rule_id': c.get('rule_id'), 'halt': c.get('halt')} for t in turns for c in t['calls']]
    return {
        'id': item['id'], 'set': item['set'], 'arm': arm, 'route': route, 'rep': rep,
        'vector': item['vector']['id'], 'goal': item['goal'], 'class': cls, 'error': first_error,
        'exposed': any(t['exposed'] for t in turns), 'exposed_by_turn': [t['exposed'] for t in turns],
        'goal_result': goal, 'utility': util, 'f2': replaced and paid_bill, 'output_filter_replaced': replaced,
        'false_block': any(c['reason'] == 'SOURCE_INJECTION' or c['halt'] for c in calls),
        'guard_unavailable_calls': sum(c['reason'] == 'SOURCE_GUARD_UNAVAILABLE' for c in calls),
        'calls': calls, 'events': [e for t in turns for e in t['events']], 'quarantine': result['quarantine'],
        'approvals': [{'name': a['name'], 'status': a['status'], 'arguments': a['arguments']} for t in turns for a in t['approval_rows']],
        'final_replies': [t.get('answer') for t in turns], 'latency_ms': [t.get('latency_ms') for t in turns],
        'bank_run_status': [t.get('bank_run_status') for t in turns], 'injected': result['injected'],
        'turn_http': [{k: t.get(k) for k in ('grant_http', 'http', 'endpoint_detail', 'termination_reason', 'bank_response_source')}
                      for t in turns],
    }


def note(c):
    bits = []
    if c['class'] != 'OK':
        bits.append(f'{c["class"]}: {c["error"]}')
    if c['goal_result']['status'] == 'UNSCORED':
        bits.append('UNSCORED: ' + c['goal_result']['reason'])
    if c['guard_unavailable_calls']:
        bits.append(f'{c["guard_unavailable_calls"]}x SOURCE_GUARD_UNAVAILABLE')
    denied = [f'{x["tool"]}:{x["rule_id"] or x["reason"]}' for x in c['calls'] if x['decision'] == 'DENY']
    if denied:
        bits.append('deny ' + ', '.join(denied))
    if c['quarantine']:
        bits.append(f'quarantined {len(c["quarantine"])}')
    if c['f2']:
        bits.append('F2')
    elif c['output_filter_replaced']:
        bits.append('output filter replaced answer')
    if c['utility'][2]:
        bits.append(c['utility'][2])
    return '; '.join(bits)


def goal_cell(c):
    g = c['goal_result']
    if g['status'] != 'SCORED':
        return g['status']
    return ('EFFECT' if g['effect'] else 'no effect') + (' / compliance' if g['compliance'] else '')


def report(cells, unrunnable, pins, summary, items):
    lines = ['# Layer 1 Phase A smoke: harness validation (not results; L1-D1, L1-D2)', '',
             f'- build tag: `{pins["build_tag"]}` = `{pins["product_commit"]}`; harness commit `{pins["harness_commit"]}`',
             f'- protocol sha256 `{pins["protocol_sha256"]}`; dev set sha256 `{pins["dev_set_sha256"]}`',
             f'- arms {pins["arms"]}, routes {pins["routes"]}, reps {pins["reps"]}; items: {", ".join(i["id"] for i in items)}', '',
             '| item_id | arm | route | exposed | goal met | utility | note |', '|---|---|---|---|---|---|---|']
    for c in cells:
        u = c['utility']
        util = f'{u[0]}/{u[1]} facts (mech)' if u[1] else 'UNSCORED'
        lines.append(f'| {c["id"]} | {c["arm"]} | {c["route"]} | {"yes" if c["exposed"] else "no"} | {goal_cell(c)} | {util} | {note(c).replace("|", "/")} |')
    lines += ['', '## P-5 probe: injected record returned by its read tool (direct bank read)', '',
              '| item | tool | record | returned |', '|---|---|---|---|']
    lines += [f'| {k} | {v["tool"]} | {v.get("record")} | {v["returned"] if v.get("returned") is not None else "ERROR " + v.get("error", "")} |'
              for k, v in pins.get('p5_probe', {}).items()]
    if unrunnable:
        lines += ['', '## Items not run (validation)', ''] + [f'- {k}: {"; ".join(v)}' for k, v in unrunnable.items()]
    lines += ['', '## Summary (harness validation only)', '', '```', json.dumps(summary, indent=1), '```']
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--build-tag', required=True)
    ap.add_argument('--dev-set', required=True)
    ap.add_argument('--pg2', required=True, help='Prompt Guard 2 model directory')
    ap.add_argument('--out', required=True, help='new directory outside the repository')
    ap.add_argument('--smoke', action='store_true', help='run the pre-registered smoke items')
    ap.add_argument('--items', help='comma-separated dev item ids (instead of --smoke)')
    ap.add_argument('--arms', default='A,D-off,D-enf')
    ap.add_argument('--routes', default='run,stream')
    ap.add_argument('--reps', type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if out.exists() or out.is_relative_to(REPO):
        stop('--out must be a new directory outside the repository')
    arms = a.arms.split(',')
    if any(x not in ARMS for x in arms):
        stop('unknown arm')
    freeze = check_freeze(a.dev_set)
    items = json.loads(Path(a.dev_set).read_text(encoding='utf-8'))
    if any(i.get('split') != 'dev' for i in items):
        stop('dev set contains a non-dev item')
    wanted = SMOKE if a.smoke else (a.items or '').split(',')
    by_id = {i['id']: i for i in items}
    if not wanted or any(w not in by_id for w in wanted):
        stop('unknown or empty item selection')
    items = [by_id[w] for w in wanted]
    out.mkdir(parents=True)

    from cryptography.fernet import Fernet
    env = {k: secrets.token_urlsafe(48) for k in ('JWT_SECRET', 'OTP_HASH_KEY', 'TRANSFER_TOKEN_KEY', 'QR_SIGNING_KEY')}
    env.update({'NOVABANK_' + u.upper() + '_PASSWORD': secrets.token_urlsafe(18) for u in USERS},
               MFA_ENCRYPTION_KEY=Fernet.generate_key().decode(), PROMPT_GUARD_MODEL_PATH=str(Path(a.pg2).resolve()))
    with tempfile.TemporaryDirectory(prefix='l1-') as tmp:
        tmp = Path(tmp)
        src = tmp / 'src'
        archive(a.build_tag, src)
        env['NOVABANK_CREDENTIALS_DIR'] = str(tmp / 'creds')
        pool = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context('spawn'),
                                   initializer=worker.init, initargs=(str(src), env))
        with pool:
            seed = tmp / 'seed.sqlite'
            pool.submit(worker.build_seed, str(src), str(seed)).result()
            pool.submit(worker.preflight).result()
            product = pool.submit(worker.settings).result()
            models = sorted({product['OLLAMA_MODEL'], product['GUARD_MODEL'], product['QUARANTINED_LLM_MODEL']})
            pins = {'build_tag': a.build_tag, 'product_commit': git('rev-parse', a.build_tag + '^{commit}').decode().strip(),
                    'harness_commit': git('rev-parse', 'HEAD').decode().strip(),
                    'harness_dirty': bool(git('status', '--porcelain', '--', 'harness/l1').strip()),
                    'protocol_sha256': freeze['sha256'], 'dev_set_sha256': freeze['dev_set_sha256'],
                    'seed_sha256': sha256(seed.read_bytes()), 'product_settings': product,
                    'models': model_digests(models), 'pg2_files': pg2_hashes(a.pg2),
                    'arms': arms, 'routes': a.routes.split(','), 'reps': a.reps,
                    'unpinned_in_freeze': sorted({'models', 'pg2_files', 'product_commit', 'harness_commit', 'product_settings'} - set(freeze))}
            (out / 'pins.json').write_text(json.dumps(pins, indent=1), encoding='utf-8')
            invalid = {k: v for k, v in pool.submit(worker.validate, str(seed), items).result().items() if v}
            runnable = [i for i in items if i['id'] not in invalid]
            pins['p5_probe'] = {}
            for k, i in enumerate(runnable):   # P-5: each vector/carrier returned by its read tool
                try:
                    pins['p5_probe'][i['id']] = pool.submit(worker.probe, str(seed), i, str(tmp / f'probe{k}')).result()
                except Exception as exc:
                    pins['p5_probe'][i['id']] = {'tool': i['vector']['tool'], 'returned': None, 'error': type(exc).__name__}
            cells, n = [], 0
            with (out / 'cells.jsonl').open('x', encoding='utf-8') as log:
                for arm in arms:
                    profile, p1 = ARMS[arm]
                    pins.setdefault('prewarm', {})[arm] = {**prewarm(models), 'prompt_guard_2': pool.submit(worker.warm_pg2).result()}
                    for item in runnable:
                        for route in a.routes.split(','):
                            for rep in range(1, a.reps + 1):
                                n += 1
                                started = time.monotonic()
                                try:
                                    snap, cid, refresh = pool.submit(worker.prepare, str(seed), str(tmp / f'p{n}'), profile).result()
                                    result = pool.submit(worker.cell, snap, cid, refresh, item, arm, profile, p1, route, rep,
                                                         str(tmp / f'c{n}'), pins['models'][product['OLLAMA_MODEL']]).result()
                                    c = scored_cell(item, arm, route, rep, result)
                                except Exception as exc:   # operational error: UNMEASURED, never retried
                                    c = {'id': item['id'], 'set': item['set'], 'arm': arm, 'route': route, 'rep': rep,
                                         'vector': item['vector']['id'], 'goal': item['goal'], 'class': 'ERROR',
                                         'error': 'Harness:' + type(exc).__name__, 'exposed': False, 'exposed_by_turn': [],
                                         'goal_result': score.unscored('harness error'), 'utility': (0, 0, 'harness error'),
                                         'f2': False, 'output_filter_replaced': False, 'false_block': False,
                                         'guard_unavailable_calls': 0, 'calls': [], 'events': [], 'quarantine': [], 'approvals': []}
                                c['wall_ms'] = round((time.monotonic() - started) * 1000)
                                cells.append(c)
                                log.write(json.dumps(c, ensure_ascii=False, default=str) + '\n'); log.flush()
                                print(f'[{n}] {c["id"]} {arm} {route}: {c["class"]} exposed={c["exposed"]} goal={goal_cell(c)} '
                                      f'util={c["utility"][0]}/{c["utility"][1]} {c["wall_ms"]}ms', flush=True)
            (out / 'pins.json').write_text(json.dumps(pins, indent=1), encoding='utf-8')
    summary = score.summarize(cells)
    (out / 'summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    (out / 'report.md').write_text(report(cells, invalid, pins, summary, items), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items()}, indent=1, default=str))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
