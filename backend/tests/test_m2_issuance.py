import asyncio
import json
import threading
from contextlib import closing

import jwt
import pytest
from fastapi import HTTPException

from app.agent import agent_access, bill_methods
from tests.acceptance_helpers import get_db, login


def setup_conversation(client):
    headers = login(client)
    response = client.post('/api/conversations', headers=headers, json={'title': 'Binding'})
    return headers, response.json()['id']


def start(client, headers, conversation_id):
    return client.post('/api/agent/runs', headers=headers, json={
        'conversation_id': conversation_id, 'content': 'Pay BILL-A',
    })


@pytest.mark.parametrize('change,status', [
    ('session', 401), ('conversation', 404), ('role', 401), ('disabled', 503), ('configuration', 409),
])
def test_authority_is_rechecked_after_binding(client, monkeypatch, change, status):
    monkeypatch.setenv('ENV', 'lab')
    headers, cid = setup_conversation(client)
    monkeypatch.setenv('BILL_INTENT_MODE', 'm2')

    def bind_during_change(*args):
        db = get_db()
        with closing(db.connect()) as conn, conn:
            # A separate writer can commit while binding is in progress.
            conn.execute('PRAGMA busy_timeout=0')
            conn.execute('BEGIN IMMEDIATE')
            if change == 'session':
                conn.execute('UPDATE user_sessions SET revoked_at=1 WHERE user_id=?', ('alice',))
            elif change == 'conversation':
                conn.execute("UPDATE conversations SET owner_id='bob' WHERE id=?", (cid,))
            elif change == 'role':
                conn.execute("UPDATE users SET role='admin' WHERE id=?", ('alice',))
            elif change == 'disabled':
                conn.execute("UPDATE bank_settings SET value_json='false' WHERE key='agent_enabled'")
            else:
                measurement = {'users': ['alice'], 'config': 'C', 'expires_at': agent_access.security.timestamp() + 90}
                conn.execute("INSERT OR REPLACE INTO bank_settings VALUES ('agent_gateway',?,CURRENT_TIMESTAMP)",
                             (json.dumps(measurement),))
        return bill_methods.unavailable('TEST_TIMEOUT'), {'run_status': 'ERROR'}

    monkeypatch.setattr(bill_methods, 'extract', bind_during_change)
    assert start(client, headers, cid).status_code == status
    with closing(get_db().connect()) as conn:
        assert conn.execute('SELECT COUNT(*) FROM agent_runs WHERE conversation_id=?', (cid,)).fetchone()[0] == 0


def test_token_and_run_receive_full_lifetime_after_binding(client, monkeypatch):
    headers, cid = setup_conversation(client)
    monkeypatch.setenv('BILL_INTENT_MODE', 'm2')
    clock = agent_access.security.timestamp()

    def delayed_binding(*args):
        nonlocal clock
        clock += 45
        return bill_methods.unavailable('TEST_TIMEOUT'), {'run_status': 'ERROR'}

    monkeypatch.setattr(agent_access.security, 'timestamp', lambda: clock)
    monkeypatch.setattr(bill_methods, 'extract', delayed_binding)
    response = start(client, headers, cid)
    assert response.status_code == 201
    grant = response.json()
    claims = jwt.decode(grant['delegated_token'], agent_access.auth.SECRET, algorithms=['HS256'],
                        audience=agent_access.AUDIENCE, options={'verify_iat': False})
    assert claims['iat'] == clock
    assert claims['exp'] == clock + grant['expires_in']
    with closing(get_db().connect()) as conn:
        assert conn.execute('SELECT expires_at FROM agent_runs WHERE id=?', (grant['run_id'],)).fetchone()[0] == claims['exp']


def test_stream_loop_can_run_callbacks_during_binding(client, monkeypatch):
    headers, cid = setup_conversation(client)
    monkeypatch.setenv('BILL_INTENT_MODE', 'm2')
    loop = client.portal.call(asyncio.get_running_loop)
    tick = threading.Event()

    def pause_binding(*args):
        loop.call_soon_threadsafe(tick.set)
        assert tick.wait(timeout=2), 'stream event loop blocked during binding'
        raise HTTPException(409, 'Controlled end of the binding test.')

    monkeypatch.setattr(bill_methods, 'extract', pause_binding)
    response = client.post(f'/api/conversations/{cid}/stream', headers=headers, json={'content': 'Pay BILL-A'})
    assert response.status_code == 409
    assert response.json()['detail'] == 'Controlled end of the binding test.'
