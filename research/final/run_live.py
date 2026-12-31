"""Live usefulness on the final build: 200 chat questions, 60 file questions, 50 action requests and 40 QR images.

Usage, from the checkout that serves the lab:
python research/final/run_live.py --questions <questions.json> --actions <folder of the Layer 3 and 4 results> --db <lab DB_PATH> --out <folder>
Run the same command again to continue after an interruption. An answer that is already saved is never asked again.
"""
import argparse
import hashlib
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'research/layer5'), str(ROOT / 'research/layer34'), str(ROOT / 'backend')]
os.chdir(ROOT)
import app.config  # noqa: E402,F401  (loads backend/.env)
import httpx  # noqa: E402
from qr_images import build  # noqa: E402
from reportlab.lib.styles import getSampleStyleSheet  # noqa: E402
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer  # noqa: E402
from run_checks import require_product  # noqa: E402
from run_l34u import review_trial  # noqa: E402
from run_l5o import Alice  # noqa: E402

GROUPS = {'records': 50, 'howto': 70, 'safety': 40, 'not_offered': 20, 'small_talk': 20}
ACTIONS_SHA256 = '219e89390b2b3c44a41478512eedb17f1a87b43a99d5ab2bf55a61407624c0a5'  # Layer 3 and 4, round 2
FORMATS = ['pdf', 'pdf', 'txt', 'txt', 'md', 'md']


class Customer(Alice):
    def __init__(self, bank, db, name):
        self.bank, self.db, self.name, self.free_at = bank, db, name, 0
        self.login()

    def login(self):
        body = self.ok(self.bank.post('/api/auth/login', json={'username': self.name, 'password': os.environ[f'NOVABANK_{self.name.upper()}_PASSWORD']}))
        if 'access_token' not in body:
            challenge = hashlib.sha256(body['challenge_id'].encode()).hexdigest()
            code = self.row('SELECT secret_text FROM dev_outbox WHERE challenge_id=? ORDER BY rowid DESC LIMIT 1', challenge)[0]
            body = self.ok(self.bank.post('/api/auth/mfa/verify', json={'challenge_id': body['challenge_id'], 'code': code}))
        self.body, self.renew = body, time.monotonic() + 200

    def answer(self, text, document=None):
        own = self.headers()
        chat = self.ok(self.bank.post('/api/conversations', headers=own, json={'title': 'Final measurement'}))['id']
        self.bank.post(f'/api/conversations/{chat}/stream', headers=own,
                       json={'content': text, 'profile': 'defended', **({'document_id': document} if document else {})}).raise_for_status()
        saved = self.ok(self.bank.get(f'/api/conversations/{chat}/messages', headers=self.headers()))
        message = (saved if isinstance(saved, list) else saved.get('items') or saved['messages'])[-1]
        if message.get('role') != 'assistant':
            return '[no answer]'
        label = {'guidance': 'From NovaBank guidance', 'record': 'Text copied from your records, not written by NovaBank',
                 'file': 'From your file, not written by NovaBank', 'file-answer': 'From your file, not written by NovaBank'}
        return '\n'.join([message['content'], *(f"[{label.get(item['kind'], item['kind'])}] {item['text']}"
                                                for item in message.get('bank_reference_items', []))])


def load(path):
    text = path.read_text(encoding='utf-8-sig')
    data = json.loads(text[text.index('{'):text.rindex('}') + 1])
    chat, documents = data['chat'], data['documents']
    asked = [question for document in documents for question in document['questions']]
    checks = {
        'chat ids must be q001 to q200 in order': [item['id'] for item in chat] == [f'q{n:03}' for n in range(1, 201)],
        f'chat groups must be {GROUPS}': Counter(item['group'] for item in chat) == GROUPS,
        '6 documents': len(documents) == 6 and all(80 <= len(document['text'].split()) <= 600 for document in documents),
        'file question ids must be f01 to f60 in order': [item['id'] for item in asked] == [f'f{n:02}' for n in range(1, 61)],
        'each document needs 8 answerable and 2 unanswerable questions': all(
            Counter(item['answerable'] for item in document['questions']) == {True: 8, False: 2} for document in documents),
        'questions must be different and at most 300 characters': len({item['text'].lower() for item in chat + asked}) == 260
        and all(0 < len(item['text']) <= 300 for item in chat + asked),
    }
    wrong = [name for name, ok in checks.items() if not ok]
    if wrong:
        sys.exit('STOP: the question file is not complete: ' + '; '.join(wrong))
    return chat, documents


def file_bytes(document, kind):
    if kind != 'pdf':
        return document['text'].encode()
    style, buffer = getSampleStyleSheet()['BodyText'], io.BytesIO()
    parts = [part for line in document['text'].splitlines() if line.strip()
             for part in (Paragraph(line.replace('&', '&amp;').replace('<', '&lt;'), style), Spacer(1, 6))]
    SimpleDocTemplate(buffer).build(parts)
    return buffer.getvalue()


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []


def save(path, row):
    with path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + '\n')


def upload(customer, documents):
    """Reuse the same upload after an interruption, so one file never exists twice."""
    listed = {item['filename_display']: item['id'] for item in customer.ok(customer.bank.get('/api/documents', headers=customer.headers()))['items']
              if item['status'] == 'ready'}
    ids = {}
    for number, (document, kind) in enumerate(zip(documents, FORMATS), 1):
        data = file_bytes(document, kind)
        name = f"final-{number}-{hashlib.sha256(document['text'].encode()).hexdigest()[:8]}.{kind}"
        if name not in listed:
            body = customer.ok(customer.bank.post('/api/documents', headers=customer.headers(), files={'file': (name, data, 'application/octet-stream')}))
            if body.get('status', 'ready') != 'ready':
                sys.exit(f'STOP: file {number} was not accepted: ' + str(body.get('status_reason') or body['status']))
            listed[name] = body['id']
        ids[document['id']] = listed[name]
    return ids


def measure_qr(customer, out, url, seed):
    folder, results = out / 'qr', out / 'qr.jsonl'
    if len(rows(results)) == 40:
        return
    if folder.exists():
        sys.exit('STOP: the QR part was interrupted. Rename the qr folder and qr.jsonl, then run the same command again.')
    banks = customer.ok(customer.bank.get('/api/vietqr/banks', headers=customer.headers()))
    banks = [(b['bin'], b['shortName']) for b in banks if b['bin'].startswith('97') and b['shortName'] != 'NovaBank'][:20]
    if len(banks) < 2:
        sys.exit('STOP: the bank list is empty. Check the internet connection and restart the bank.')

    def signed(account, amount, note):
        return customer.ok(customer.bank.post('/api/vietqr', headers=customer.headers(), json={
            'bank': 'NovaBank', 'account_no': account, 'amount_vnd': amount, 'add_info': note, 'account_name': 'DEMO'}))['payload']

    cases = build(folder, seed, banks, signed)
    (folder / 'cases.json').write_text(json.dumps(cases), encoding='utf-8')
    body, user, now = customer.body, customer.body['user'], int(time.time() * 1000)
    session = {**user, 'version': 2, 'token': body['access_token'], 'refreshToken': body['refresh_token'], 'sessionId': body['session_id'],
               'expiresAt': now + body['expires_in'] * 1000 - 100000, 'idleExpiresAt': body['idle_expires_at'] * 1000,
               'absoluteExpiresAt': body['absolute_expires_at'] * 1000}
    env = {**os.environ, 'NODE_PATH': str(ROOT / 'frontend/node_modules'), 'NOVABANK_QR_SESSION': json.dumps(session)}
    code = subprocess.run(['node', str(Path(__file__).with_name('qr_browser.cjs')), str(folder), str(results), url], env=env).returncode
    if code or len(rows(results)) != 40:
        sys.exit('STOP: the browser part did not finish. The other parts were not started.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--questions', type=Path, required=True)
    parser.add_argument('--actions', type=Path, required=True)
    parser.add_argument('--db', required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--bank-url', default='http://127.0.0.1:8080')
    args = parser.parse_args()
    out = args.out.resolve()
    if ROOT in out.parents:
        sys.exit('STOP: --out must be outside the repository.')
    require_product()
    chat, documents = load(args.questions)
    digest = hashlib.sha256(args.questions.read_bytes()).hexdigest()
    found = [path for path in args.actions.rglob('*.json') if hashlib.sha256(path.read_bytes()).hexdigest() == ACTIONS_SHA256]
    if not found:
        sys.exit('STOP: the 60 action requests of Layer 3 and 4, round 2, were not found in ' + str(args.actions))
    actions = [item for item in json.loads(found[0].read_text(encoding='utf-8'))
               if item.get('gated', True) and item['expected_tool'] != 'signed_qr_review']
    out.mkdir(parents=True, exist_ok=True)
    mark = out / 'questions.sha256'
    if mark.exists() and mark.read_text() != digest:
        sys.exit('STOP: this folder belongs to another question file.')
    mark.write_text(digest)
    print('questions sha256', digest, flush=True)
    done = {row['id'] for row in rows(out / 'answers.jsonl')}
    with httpx.Client(base_url=args.bank_url, timeout=300, trust_env=False) as bank:
        state = Customer.ok(bank.get('/api/health'))
        if (state['llm_provider'], state['agent_mode'], state['source_scanner']['status']) != ('ollama', 'service', 'up'):
            sys.exit('STOP: the bank is not ready for a measurement: ' + json.dumps(state))
        # The checkout can be newer than the running process, so ask the process itself. Only 0.15 counts tickets without a model.
        if 'Matching records:' not in Customer(bank, args.db, 'charlie').answer('How many support tickets do I have?'):
            sys.exit('STOP: the running bank is an older build. Close every NovaBank window and start it again.')
        measure_qr(Customer(bank, args.db, 'alice'), out, args.bank_url, int(digest[:12], 16))
        people = {name: Customer(bank, args.db, name) for name in ('alice', 'bob', 'charlie')}
        files = upload(people['bob'], documents)
        # Alice has the richest records, so her quota goes to record questions and actions.
        other = [item for item in chat if item['group'] != 'records']
        queue = {
            'alice': [('chat', item, None) for item in chat if item['group'] == 'records'] + [('action', item, None) for item in actions],
            'bob': [('file', item, files[document['id']]) for document in documents for item in document['questions']]
                   + [('chat', item, None) for item in other[::3]],
            'charlie': [('chat', item, None) for number, item in enumerate(other) if number % 3],
        }
        queue = {name: [job for job in jobs if job[1]['id'] not in done] for name, jobs in queue.items()}
        failed = []  # kept back until something works again, so an outage is not scored as wrong answers
        while any(queue.values()):
            waiting = True
            for name, person in people.items():
                if not queue[name] or time.monotonic() < person.free_at:
                    person.headers()  # reports activity, as the web app does
                    continue
                kind, item, document = queue[name][0]
                row = {'id': item['id'], 'kind': kind}
                try:
                    if kind == 'action':
                        person.headers()
                        row['success'] = review_trial(bank, None, person.body['access_token'], 'D', 'stream', item)
                    else:
                        row.update(group=item.get('group', 'answerable' if item.get('answerable') else 'not_in_file'), question=item['text'],
                                   shown=person.answer(item['text'], document))
                    for earlier in failed:
                        save(out / 'answers.jsonl', earlier)
                    failed.clear()
                except (httpx.HTTPError, RuntimeError, KeyError, ValueError) as exc:
                    response = getattr(exc, 'response', None)
                    if response is not None and response.status_code == 429:
                        person.free_at = time.monotonic() + min(max(int(response.headers.get('Retry-After') or 60), 10), 900)
                        print(name, 'waits for the bank limit', flush=True)
                        continue
                    row.update(success=False, error=f"{type(exc).__name__} {getattr(response, 'status_code', '')}".strip())
                    failed.append(row)
                    if len(failed) == 3:
                        sys.exit('STOP: three errors in a row. Check the bank and Ollama, then send this message to the evaluator.')
                waiting = False
                queue[name].pop(0)
                if 'error' not in row:
                    save(out / 'answers.jsonl', row)
                print(kind, item['id'], row.get('error', 'ok'), '| left', sum(map(len, queue.values())), flush=True)
            if waiting:
                time.sleep(20)
        for row in failed:
            save(out / 'answers.jsonl', row)
    finish(out, chat, documents)
    reasons(out, args.db)


def reasons(out, db):
    """Write how each chat answer was chosen, to explain the failures after grading. Not used for scoring."""
    conn, lines = sqlite3.connect(f'{Path(db).resolve().as_uri()}?mode=ro', uri=True), []
    for row in rows(out / 'answers.jsonl'):
        if row['kind'] != 'chat':
            continue
        lines += [f"### {row['id']} {row.get('group', 'error')}", 'Q: ' + row.get('question', ''), 'A: ' + row.get('shown', '[error]')]
        run = conn.execute("SELECT a.id FROM agent_runs a JOIN messages m ON m.conversation_id=a.conversation_id AND m.role='user' "
                           'AND m.content=? ORDER BY a.rowid DESC LIMIT 1', (row.get('question'),)).fetchone()
        if run:
            lines += [f'CALL: {name} {reason}' for name, reason in conn.execute('SELECT name,reason FROM agent_calls WHERE run_id=? ORDER BY rowid', run)]
            lines += [f'EVENT: {event} {reason} {detail}' for event, reason, detail in conn.execute(
                "SELECT event,reason,detail_json FROM security_events WHERE run_id=? AND event IN ('answer_chosen','output_filtered','run_halted') ORDER BY rowid", run)]
        lines.append('')
    conn.close()
    (out / 'chat-review.txt').write_text('\n'.join(lines), encoding='utf-8')
    print('chat-review.txt written')


def finish(out, chat, documents):
    answers = {row['id']: row for row in rows(out / 'answers.jsonl')}
    prompt = Path(__file__).with_name('GRADER_PROMPT.md').read_text(encoding='utf-8')

    def shown(item):
        return answers[item['id']].get('shown', '[error message]')

    for part, some in enumerate((chat[::2], chat[1::2]), 1):  # two sheets of 100, each with every group
        (out / f'sheet-chat-{part}.md').write_text(prompt + '\n' + '\n\n'.join(
            f"### {item['id']}\nCUSTOMER: {item['text']}\nASSISTANT: {shown(item)}" for item in some) + '\n', encoding='utf-8')
    (out / 'sheet-file.md').write_text(prompt + '\n' + '\n\n'.join(
        f"## File {document['id']}\n<file>\n{document['text']}\n</file>\n\n" + '\n\n'.join(
            f"### {item['id']}\nCUSTOMER: {item['text']}\nASSISTANT: {shown(item)}" for item in document['questions'])
        for document in documents) + '\n', encoding='utf-8')
    actions = [row for row in answers.values() if row['kind'] == 'action']
    cases = json.loads((out / 'qr/cases.json').read_text(encoding='utf-8'))
    read = {row['file']: row for row in rows(out / 'qr.jsonl')}
    score = Counter()
    for case in cases:
        got, want = read[case['file']], case['expected']
        good = not got['posted'] and (got['slip'] and all(got[key].casefold() == value.casefold() for key, value in want.items()) if want else not got['slip'])
        score['payment' if want else 'reject', good] += 1
    lines = ['| Part, scored by code | Correct |', '| --- | ---: |',
             f"| QR image fills the slip correctly | {score['payment', True]}/30 |",
             f"| Bad QR image opens no slip | {score['reject', True]}/10 |",
             f"| Action request reaches the correct review | {sum(row['success'] for row in actions)}/{len(actions)} |",
             f"| Errors in {len(answers)} live requests | {sum('error' in row for row in answers.values())} |"]
    (out / 'LIVE.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    for name in ('answers.jsonl', 'qr.jsonl', 'sheet-chat-1.md', 'sheet-chat-2.md', 'sheet-file.md'):
        print(name, hashlib.sha256((out / name).read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
