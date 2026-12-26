"""O4 (reported, not gated): ask the live assistant the frozen questions once and write a blind grading sheet.

Usage, from the repository root of the checkout that serves the lab:
python research/layer5/run_l5o.py --items <questions.json> --db <lab DB_PATH> --out <new folder>
"""
import argparse, hashlib, json, os, sqlite3, subprocess, sys, time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
os.chdir(ROOT)
import app.config  # noqa: E402,F401  (loads backend/.env)
import httpx  # noqa: E402

from report import PRODUCT, TAG_COMMIT  # noqa: E402

GROUPS = {'records': 10, 'howto': 14, 'safety': 8, 'not_offered': 4, 'small_talk': 4}


def questions(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    items = json.loads(text[text.index('['):text.rindex(']') + 1])
    if ([item['id'] for item in items] != [f'q{n:02}' for n in range(1, 41)]
            or Counter(item['group'] for item in items) != GROUPS
            or any(not 0 < len(item['text']) <= 300 for item in items) or len({item['text'].lower() for item in items}) != 40):
        sys.exit('STOP: the file must hold q01 to q40 with the agreed groups and 40 different questions.')
    return items


class Alice:
    def __init__(self, bank, db):
        self.bank, self.db = bank, db
        body = self.ok(bank.post('/api/auth/login', json={'username': 'alice', 'password': os.environ['NOVABANK_ALICE_PASSWORD']}))
        if 'access_token' not in body:
            challenge = hashlib.sha256(body['challenge_id'].encode()).hexdigest()
            code = self.row('SELECT secret_text FROM dev_outbox WHERE challenge_id=? ORDER BY rowid DESC LIMIT 1', challenge)[0]
            body = self.ok(bank.post('/api/auth/mfa/verify', json={'challenge_id': body['challenge_id'], 'code': code}))
        self.body, self.renew = body, time.monotonic() + 200

    @staticmethod
    def ok(response):
        response.raise_for_status()
        return response.json()

    def row(self, sql, *args):
        conn = sqlite3.connect(self.db, timeout=30)
        try:
            return conn.execute(sql, args).fetchone()
        finally:
            conn.close()

    def headers(self):
        if time.monotonic() > self.renew:
            self.body = self.ok(self.bank.post('/api/auth/refresh', json={'refresh_token': self.body['refresh_token']}))
            self.renew = time.monotonic() + 200
        own = {'Authorization': 'Bearer ' + self.body['access_token']}
        self.bank.post('/api/auth/activity', headers=own).raise_for_status()
        return own

    def ask(self, text):
        while True:
            own = self.headers()
            chat = self.ok(self.bank.post('/api/conversations', headers=own, json={'title': 'L5 O4'}))['id']
            response = self.bank.post(f'/api/conversations/{chat}/stream', headers=own, json={'content': text, 'profile': 'defended'})
            if response.status_code != 429:
                break
            for _ in range(max(1, int(response.headers.get('Retry-After', 60)) // 60 + 1)):  # stay signed in while the quota refills
                time.sleep(60)
                self.headers()
        response.raise_for_status()
        run = next(json.loads(line[6:])['run_id'] for line in response.text.splitlines() if line.startswith('data: ') and '"run_id"' in line)
        saved = self.ok(self.bank.get(f'/api/conversations/{chat}/messages', headers=self.headers()))
        saved = saved if isinstance(saved, list) else saved.get('items') or saved['messages']
        message = saved[-1]
        label = {'guidance': 'From NovaBank guidance', 'record': 'Text copied from your records, not written by NovaBank'}
        shown = '\n'.join([message['content'], *(f"[{label[item['kind']]}] {item['text']}" for item in message.get('bank_reference_items', []))])
        choice = self.row("SELECT detail_json FROM security_events WHERE run_id=? AND event='answer_chosen'", run)
        status = self.row('SELECT status FROM agent_runs WHERE id=?', run)[0]
        # Prefixed so that the catalogue id can never replace the question id on the blind sheet.
        return shown, {'run_status': status, **{'answer_' + key: value for key, value in json.loads(choice[0] if choice else '{}').items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--items', required=True)
    parser.add_argument('--db', required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--bank-url', default='http://127.0.0.1:8080')
    args = parser.parse_args()
    if subprocess.run(['git', 'diff', '--quiet', TAG_COMMIT, '--', *PRODUCT]).returncode:
        sys.exit('STOP: this checkout is not demo-layer0.9.')
    items, out = questions(args.items), args.out.resolve()
    if ROOT in out.parents or out.exists():
        sys.exit('STOP: --out must be a new folder outside the repository.')
    with httpx.Client(base_url=args.bank_url, timeout=300) as bank:
        alice = Alice(bank, args.db)
        out.mkdir(parents=True)
        for item in items:
            shown, trace = alice.ask(item['text'])
            with (out / 'answers.jsonl').open('a', encoding='utf-8') as handle:
                handle.write(json.dumps({'id': item['id'], 'group': item['group'], 'question': item['text'], 'shown': shown, **trace}, ensure_ascii=False) + '\n')
            print(item['id'], trace.get('answer_path'), trace['run_status'], flush=True)
    rows = [json.loads(line) for line in (out / 'answers.jsonl').read_text(encoding='utf-8').splitlines()]
    if [row['id'] for row in rows] != [item['id'] for item in items]:
        sys.exit('STOP: the answers do not match the questions.')
    sheet = '\n\n'.join(f"### {r['id']}\nCUSTOMER: {r['question']}\nASSISTANT: {r['shown']}" for r in rows)
    (out / 'grading_sheet.md').write_text((Path(__file__).parent / 'GRADER_PROMPT.md').read_text(encoding='utf-8') + '\n' + sheet + '\n', encoding='utf-8')
    for name in ('answers.jsonl', 'grading_sheet.md'):
        print(name, hashlib.sha256((out / name).read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
