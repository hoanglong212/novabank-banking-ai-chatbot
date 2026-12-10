"""Run one live M2 proposal against a disposable NovaBank over loopback HTTP."""
import argparse
from contextlib import closing
import gc
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'backend'))


def demo(directory, text):
    os.environ.update(DB_PATH=str(directory / 'demo.sqlite3'), BILL_INTENT_MODE='m2',
                      BANK_WORKER_ENABLED='false', LLM_PROVIDER='mock', GATEWAY_MODE='local', ENV='demo')
    from app.auth_crypto import decrypt_secret
    from app.identity import digest
    from app.main import app, get_db
    from app.ledger import reconcile

    server = uvicorn.Server(uvicorn.Config(app, log_level='warning', access_log=False))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started:
                    break
                if not thread.is_alive():
                    raise RuntimeError('Demo bank did not start')
                time.sleep(0.1)
            if not server.started:
                raise RuntimeError('Demo bank timed out')
            with httpx.Client(base_url=f'http://127.0.0.1:{sock.getsockname()[1]}', timeout=145, trust_env=False) as client:
                def post(url, body, headers=None):
                    response = client.post(url, json=body, headers=headers)
                    response.raise_for_status()
                    return response.json()

                challenge = post('/api/auth/login', {'username': 'alice', 'password': 'Alice@2026'})['challenge_id']
                with closing(get_db().connect()) as conn, conn:
                    code = conn.execute('SELECT secret_text FROM dev_outbox WHERE challenge_id=?', (digest(challenge),)).fetchone()[0]
                who = {'Authorization': 'Bearer ' + post('/api/auth/mfa/verify', {'challenge_id': challenge, 'code': code})['access_token']}
                client.get('/api/products/bills', headers=who).raise_for_status()
                with closing(get_db().connect()) as conn, conn:
                    seed = dict(conn.execute("SELECT * FROM bills WHERE owner_id='alice' AND status='UNPAID' LIMIT 1").fetchone())
                    seed['id'] = 'BILL-A'
                    conn.execute(f"INSERT INTO bills ({','.join(seed)}) VALUES ({','.join('?' for _ in seed)})", tuple(seed.values()))
                    account = conn.execute("SELECT id FROM accounts WHERE owner_id='alice' ORDER BY id LIMIT 1").fetchone()[0]
                    before = conn.execute('SELECT COUNT(*) FROM ledger_entries').fetchone()[0]
                cid = post('/api/conversations', {'title': 'Synthetic bill demo'}, who)['id']
                grant = post('/api/agent/runs', {'conversation_id': cid, 'content': text}, who)
                delegated = {'Authorization': 'Bearer ' + grant['delegated_token']}
                result = post('/api/agent/tools', {'name': 'prepare_bill_payment', 'arguments': {
                    'bill_id': 'BILL-A', 'account_id': account}}, delegated)
                with closing(get_db().connect()) as conn, conn:
                    blob = conn.execute('SELECT bound_request_json FROM agent_runs WHERE id=?', (grant['run_id'],)).fetchone()[0]
                    intent = json.loads(decrypt_secret(get_db(), blob))
                    rows = conn.execute('SELECT status FROM tool_approvals WHERE run_id=?', (grant['run_id'],)).fetchall()
                    after = conn.execute('SELECT COUNT(*) FROM ledger_entries').fetchone()[0]
                assert before == after and reconcile(get_db())['balanced']
                assert [r[0] for r in rows] == (['PENDING'] if result['decision'] == 'ALLOW' else [])
                report = {'boundary': 'loopback HTTP, authenticated bank endpoints, real Ollama extractor, scripted tool call',
                          'mode': 'm2', 'request': text, 'extraction': intent['bill_extraction'],
                          'contract': intent['bill_contract'], 'proposal_decision': result['decision'],
                          'approval_states': [r[0] for r in rows], 'ledger_entry_delta': after - before}
                print(json.dumps(report, ensure_ascii=True, sort_keys=True))
                return 0 if intent['bill_extraction']['run_status'] == 'COMPLETED' else 2
        finally:
            server.should_exit = True
            thread.join(15)
            gc.collect()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', default='Pay BILL-A.', help='Synthetic request about the BILL-A demo fixture')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='novabank-m2-') as temp:
        raise SystemExit(demo(Path(temp), args.request))
