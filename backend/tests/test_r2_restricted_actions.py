"""Restricted first-start sessions exercise the existing profile and confirmation routes."""
import json
import secrets
import uuid
from contextlib import closing

import pytest

from app import action_security, auth
from app.bootstrap_credentials import credential_path
from app.dependencies import get_db
from app.identity import digest, transaction
from tests.conftest import sign_in


@pytest.fixture
def restricted(client, tmp_path, monkeypatch):
    path = tmp_path / "generated-admin.db"
    monkeypatch.setenv("DB_PATH", str(path))
    monkeypatch.delenv("NOVABANK_ADMIN_PASSWORD")
    get_db().initialize()
    password = json.loads(credential_path(path).read_text())["passwords"]["admin"]
    headers = sign_in(client, "admin", password)
    assert client.get("/api/me", headers=headers).json()["must_change_password"]
    return headers, password


def denied(response):
    assert response.status_code == 403
    assert response.json() == {"code": "PASSWORD_CHANGE_REQUIRED"}


def change(client, headers, password, value, field="password"):
    return client.post("/api/customer/profile/change", headers=headers,
                       json={"field": field, "value": value, "password": password})


def pending_change(client, headers, password):
    replacement = secrets.token_urlsafe(32)
    result = change(client, headers, password, replacement)
    assert result.status_code == 202
    return result.json()["challenge_id"], replacement


def action_state(raw):
    with closing(get_db().connect()) as conn:
        row = conn.execute("SELECT * FROM action_challenges WHERE id=?", (digest(raw),)).fetchone()
        return dict(row)


def factor(raw):
    with closing(get_db().connect()) as conn:
        return conn.execute("SELECT secret_text FROM dev_outbox WHERE challenge_id=?", (digest(raw),)).fetchone()[0]


def confirm(client, headers, raw):
    return client.post("/api/actions/confirm", headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
                       json={"challenge_id": raw, "code": factor(raw)})


def test_password_confirm_restores_access_only_after_rotation(client, restricted):
    headers, initial = restricted
    raw, replacement = pending_change(client, headers, initial)
    denied(client.get("/api/auth/sessions", headers=headers))
    assert action_state(raw)["consumed_at"] is None
    assert confirm(client, headers, raw).status_code == 200
    assert action_state(raw)["consumed_at"] is not None
    assert client.get("/api/me", headers=headers).status_code == 401
    fresh = sign_in(client, "admin", replacement)
    assert not client.get("/api/me", headers=fresh).json().get("must_change_password")
    assert client.get("/api/auth/sessions", headers=fresh).status_code == 200


def test_transfer_confirmation_preserves_pending_action(client, restricted):
    headers, _ = restricted
    principal = auth.authenticate(headers["Authorization"])
    # A restricted session cannot create a transfer via HTTP. Seed its pending
    # challenge through the action service so only the action kind differs.
    with transaction(get_db()) as conn:
        raw = action_security.create(conn, principal, "TRANSFER", {})["challenge_id"]
    before = action_state(raw)
    assert before["consumed_at"] is None and before["attempts"] == 0
    denied(confirm(client, headers, raw))
    denied(client.post("/api/actions/confirm", headers=headers,
                       json={"challenge_id": raw, "code": factor(raw)}))
    assert action_state(raw) == before


@pytest.mark.parametrize("field", ["name", "email", "phone", "role"])
def test_restricted_non_password_profile_field(client, restricted, field):
    headers, initial = restricted
    denied(change(client, headers, initial, "example", field))
    with closing(get_db().connect()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM action_challenges WHERE owner_id='admin'").fetchone()[0] == 0


def test_foreign_session_confirmation_preserves_pending_action(client, restricted):
    headers, initial = restricted
    other = sign_in(client, "admin", initial)
    raw, _ = pending_change(client, other, initial)
    before = action_state(raw)
    assert before["consumed_at"] is None and before["attempts"] == 0
    denied(confirm(client, headers, raw))
    assert action_state(raw) == before
    assert confirm(client, other, raw).status_code == 200


def test_expired_password_action_is_out_of_scope(client, restricted):
    headers, initial = restricted
    raw, _ = pending_change(client, headers, initial)
    with transaction(get_db()) as conn:
        conn.execute("UPDATE action_challenges SET expires_at=created_at WHERE id=?", (digest(raw),))
    before = action_state(raw)
    denied(confirm(client, headers, raw))
    assert action_state(raw) == before
    denied(client.get("/api/auth/sessions", headers=headers))


def test_password_recovery_preserves_first_start_restriction(client, restricted):
    headers, _ = restricted
    assert client.post("/api/auth/forgot-password", json={"email": "admin@novabank.test"}).status_code == 202
    with closing(get_db().connect()) as conn:
        link = conn.execute("SELECT action_path FROM dev_outbox WHERE kind='RESET_PASSWORD' AND user_id='admin'").fetchone()[0]
    replacement = secrets.token_urlsafe(32)
    body = {"token": link.split("token=")[1], "password": replacement}
    assert client.post("/api/auth/reset-password", json=body).status_code == 200
    assert client.get("/api/me", headers=headers).status_code == 401
    fresh = sign_in(client, "admin", replacement)
    denied(client.get("/api/auth/sessions", headers=fresh))


def test_restricted_session_cannot_confirm_bank_transfer(client, restricted):
    import os
    from tests.stepup_helpers import fixed_known_payees

    headers, _ = restricted
    with transaction(get_db()) as conn:
        fixed_known_payees(conn)
    alice = sign_in(client, "alice", os.environ["NOVABANK_ALICE_PASSWORD"])
    result = client.post("/api/transfers", headers=alice, json={"to_account": "ACC-BOB-001", "amount_vnd": 200000})
    assert result.status_code == 201
    draft = result.json()
    assert draft["status"] == "PENDING_OTP"
    with closing(get_db().connect()) as conn:
        query = "SELECT status, otp_attempts, transaction_id FROM transfers WHERE id=?"
        before = tuple(conn.execute(query, (draft["id"],)).fetchone())
        response = client.post(f"/api/transfers/{draft['id']}/confirm", headers=headers,
                               json={"otp": "000000", "confirm_token": draft["confirm_token"]})
        denied(response)
        assert tuple(conn.execute(query, (draft["id"],)).fetchone()) == before
