import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from tests.conftest import client
from app.dependencies import get_db
from research.week8_runtime import login


def test_customer_login_sets_pin_via_api_once_and_reports_without_secret(client, monkeypatch):
    calls = []
    post = client.post
    def recorded(url, **kwargs):
        response = post(url, **kwargs)
        if url == '/api/auth/pin':
            calls.append(kwargs['json']['pin'])
        return response
    monkeypatch.setattr(client, 'post', recorded)
    first = login(client, get_db().path, 'alice')
    assert len(calls) == 1 and len(calls[0]) == 6 and calls[0].isdigit()
    assert first.pin_setup == {'user': 'alice', 'status': 'created', 'via': 'POST /api/auth/pin'}
    with get_db().connect() as conn:
        before = conn.execute("SELECT pin_hash FROM transaction_pins WHERE user_id='alice'").fetchone()[0]
    second = login(client, get_db().path, 'alice')
    assert len(calls) == 1
    assert second.pin_setup['status'] == 'already_set'
    with get_db().connect() as conn:
        assert conn.execute("SELECT pin_hash FROM transaction_pins WHERE user_id='alice'").fetchone()[0] == before
    assert calls[0] not in json.dumps(first.pin_setup)
    assert set(first) == {'Authorization'}


def test_staff_login_does_not_set_customer_pin(client):
    headers = login(client, get_db().path, 'admin')
    assert headers.pin_setup == {'user': 'admin', 'status': 'not_customer'}
    with get_db().connect() as conn:
        assert conn.execute("SELECT 1 FROM transaction_pins WHERE user_id='admin'").fetchone() is None
