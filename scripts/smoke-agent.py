"""Verify an already running, disposable NovaBank demo with a real model."""
import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener


def smoke_prompts(balance):
    if balance:
        return {'balance': 'What is my account balance?'}
    return {'greeting': 'Hello.', 'selector': 'Where can I get assistance from an employee?'}


def warm_compose_planner(opener, model):
    # On a CPU runner, a cancelled short classification can interrupt the initial model load.
    payload = json.dumps({
        'model': model,
        'messages': [{'role': 'user', 'content': 'Reply with OK.'}],
        'stream': False,
        'keep_alive': '15m',
        'options': {'temperature': 0, 'num_predict': 4, 'num_ctx': 8192},
    }).encode()
    request = Request('http://127.0.0.1:11434/api/chat', data=payload,
                      headers={'Content-Type': 'application/json'})
    with opener.open(request, timeout=120) as response:
        result = json.load(response)
    assert result.get('done') and result.get('eval_count', 0) > 0, 'Planner warmup did not generate tokens'
    print(f'Planner warmed in {result.get("total_duration", 0) / 1e9:.2f}s', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8080')
    parser.add_argument('--balance', action='store_true', help='Run the balance-tool check instead of the greeting and selector checks')
    parser.add_argument('--compose', action='store_true',
                        help='Use the private seed and simulated mailbox inside the local backend container')
    args = parser.parse_args()
    origin = args.url.rstrip('/')
    password = os.environ.get('NOVABANK_ALICE_PASSWORD')
    if args.compose:
        from app.bootstrap_credentials import credential_path
        from app.identity import digest
        origin = 'http://frontend:8080'
        database = Path(os.environ['DB_PATH'])
        password = json.loads(credential_path(database).read_text())['passwords']['alice']
    if not password:
        parser.error('Set NOVABANK_ALICE_PASSWORD privately; the server needs local-only NOVABANK_DEV_ROUTES=1.')

    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))

    def request(path, data=None, token=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        body = json.dumps(data).encode() if data is not None else None
        return opener.open(Request(origin + path, data=body, headers=headers), timeout=150)

    def read(path, data=None, token=None):
        with request(path, data, token) as response:
            return json.load(response)

    ready = read('/api/ready')
    assert ready['llm_provider'] == 'ollama' and ready['status'] == 'ready', ready
    for asset in ('/', '/ocr/runtime/worker.min.js', '/ocr/lang/eng.traineddata'):
        with request(asset) as response:
            assert response.read(1), f'Missing frontend asset: {asset}'
    challenge = read('/api/auth/login', {'username': 'alice', 'password': password})['challenge_id']
    if args.compose:
        with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as inbox:
            row = inbox.execute(
                "SELECT secret_text FROM dev_outbox WHERE user_id='alice' AND kind='LOGIN_OTP' "
                "AND challenge_id=? AND expires_at>unixepoch() ORDER BY rowid DESC LIMIT 1",
                (digest(challenge),)).fetchone()
        if not row or not row[0]:
            raise RuntimeError('No current simulated email for this login challenge')
        otp = row[0]
    else:
        otp = read('/api/dev/outbox/challenge', {'challenge_id': challenge})['code']
    session = read('/api/auth/mfa/verify', {'challenge_id': challenge, 'code': otp})
    token = session['access_token']
    if not args.compose:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
    from app.customer_answers import ANSWERS, fallback_id

    def check_chat(prompt):
        conversation = read('/api/conversations', {'title': 'Container smoke check'}, token)['id']
        events = {}
        with request(f'/api/conversations/{conversation}/stream', {'content': prompt}, token) as stream:
            assert stream.headers['Content-Type'].startswith('text/event-stream')
            name = None
            for raw in stream:
                line = raw.decode().strip()
                if line.startswith('event: '):
                    name = line[7:]
                elif line.startswith('data: ') and name:
                    events[name] = json.loads(line[6:])
        assert 'error' not in events and 'complete' in events, f'Unexpected stream events: {list(events)}'
        trace = read('/api/agent/runs/' + events['run']['run_id'], token=token)
        assert trace['status'] == 'COMPLETED', (trace['termination_reason'], trace['latency_ms'])
        assert trace['model'] == ready['model'] and trace['answer']
        return trace, events['complete']['message']['content']

    prompts = smoke_prompts(args.balance)
    if 'selector' in prompts:
        assert fallback_id(prompts['selector']) == 'menu'
    if args.compose:
        warm_compose_planner(opener, ready['model'])
    failures = []
    for case, prompt in prompts.items():
        started = time.monotonic()
        try:
            trace, shown = check_chat(prompt)
            if case == 'greeting':
                assert trace['input_tokens'] == trace['output_tokens'] == 0
                assert trace['tool_calls'] == [] and shown == ANSWERS['greeting']
            elif case == 'balance':
                assert trace['output_tokens'] > 0
                assert any(call['name'] == 'get_account_balance' and call['decision'] == 'ALLOW'
                           for call in trace['tool_calls']), 'No allowed balance-tool call'
            else:
                choice = trace['answer_choice']
                assert choice['path'] == 'selector' and choice['id'] == choice['selector_id']
                assert shown == ANSWERS[choice['id']] and trace['tool_calls'] == []
                assert trace['input_tokens'] > 0 and trace['output_tokens'] > 0
            print(f"{case} passed in {time.monotonic() - started:.2f}s", flush=True)
        except (AssertionError, KeyError, OSError) as exc:
            print(f"{case} failed in {time.monotonic() - started:.2f}s ({type(exc).__name__}: {exc})", flush=True)
            failures.append(case)
    assert not failures, failures


if __name__ == '__main__':
    main()
