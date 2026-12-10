"""Round-two login controls. Secrets below come from the isolated fixture or OS RNG."""
import hashlib
import logging
import uuid
import os
import secrets

import pytest
from app.dependencies import get_db
from app.bootstrap_credentials import credential_path


def begin(client, name, password):
    response = client.post("/api/auth/login", json={"username": name, "password": password})
    assert response.status_code == 202
    return response.json()


def mail(client, challenge):
    return client.post("/api/dev/outbox/challenge", json={"challenge_id": challenge})


def verify(client, challenge, code, **extra):
    return client.post("/api/auth/mfa/verify", json={"challenge_id": challenge, "code": code, **extra})


def test_challenge_requires_its_issuing_browser(client, monkeypatch):
    monkeypatch.setenv("ENV", "demo")
    challenge = begin(client, "alice", os.environ["NOVABANK_ALICE_PASSWORD"])["challenge_id"]
    code = mail(client, challenge).json()["code"]
    cookies = dict(client.cookies)
    client.cookies.clear()
    assert mail(client, challenge).status_code == 404
    assert verify(client, challenge, code).status_code == 400
    assert client.post("/api/auth/mfa/email", json={"challenge_id": challenge}).status_code == 400
    client.cookies.update(cookies)
    assert verify(client, challenge, code).status_code == 200


@pytest.mark.parametrize("generated", [False, True])
def test_admin_rotation_and_audit(client, monkeypatch, tmp_path, caplog, generated):
    import json
    monkeypatch.setenv("ENV", "demo")
    if generated:
        db_path = tmp_path / "fresh-admin.db"
        monkeypatch.setenv("DB_PATH", str(db_path))
        monkeypatch.delenv("NOVABANK_ADMIN_PASSWORD")
        get_db().initialize()
        initial = json.loads(credential_path(db_path).read_text())["passwords"]["admin"]
    else:
        initial = os.environ["NOVABANK_ADMIN_PASSWORD"]
    challenge = begin(client, "admin", initial)
    assert challenge["method"] == "email"
    raw = challenge["challenge_id"]
    code = mail(client, raw).json()["code"]
    with caplog.at_level(logging.WARNING):
        response = verify(client, raw, code)
    assert response.status_code == 200
    assert "Administrator login: SUCCESS" in caplog.text
    assert initial not in caplog.text
    with get_db().connect() as conn:
        assert conn.execute("SELECT count(*) FROM identity_audit WHERE user_id='admin' AND action='ADMIN_LOGIN_SUCCESS'").fetchone()[0] == 1
    session = response.json()
    headers = {"Authorization": "Bearer " + session["access_token"]}
    assert bool(session.get("must_change_password")) == generated
    assert bool(client.get("/api/me", headers=headers).json().get("must_change_password")) == generated
    if not generated:
        assert client.get("/api/auth/sessions", headers=headers).status_code == 200
        return

    def denied(result):
        assert result.status_code == 403
        assert result.json() == {"code": "PASSWORD_CHANGE_REQUIRED"}

    denied(client.get("/api/health", headers=headers))
    denied(client.get("/api/auth/sessions", headers=headers))
    denied(client.get("/api/dev/outbox", headers=headers))
    denied(client.post("/api/auth/refresh", json={"refresh_token": session["refresh_token"]}))

    def change(field, value):
        return client.post("/api/customer/profile/change", headers=headers,
                           json={"field": field, "value": value, "password": initial})

    denied(change("name", "Example Name"))
    assert change("password", "password" * 2).status_code == 400
    assert change("password", initial).status_code == 400
    replacement = secrets.token_urlsafe(32)
    draft = change("password", replacement)
    assert draft.status_code == 202
    challenge_id = draft.json()["challenge_id"]
    with get_db().connect() as conn:
        action_code = conn.execute("SELECT secret_text FROM dev_outbox WHERE challenge_id=?",
                                   (hashlib.sha256(challenge_id.encode()).hexdigest(),)).fetchone()[0]
    def confirm(session_headers, action, factor):
        return client.post("/api/actions/confirm", headers={**session_headers, "Idempotency-Key": uuid.uuid4().hex},
                           json={"challenge_id": action, "code": factor})

    other = begin(client, "admin", initial)["challenge_id"]
    other_session = verify(client, other, mail(client, other).json()["code"]).json()
    other_headers = {"Authorization": "Bearer " + other_session["access_token"]}
    denied(confirm(other_headers, challenge_id, action_code))
    from app import action_security, auth
    from app.identity import transaction
    with transaction(get_db()) as conn:
        principal = auth.authenticate(headers["Authorization"])
        unrelated = action_security.create(conn, principal, "PROFILE_NAME", {"value": "Example Name"})
    denied(confirm(headers, unrelated["challenge_id"], action_code))
    assert client.post("/api/auth/logout", headers=other_headers).status_code == 200
    wrong_code = str((int(action_code) + 1) % 1000000).zfill(6)
    assert confirm(headers, challenge_id, wrong_code).status_code == 400
    denied(client.get("/api/auth/sessions", headers=headers))
    changed = confirm(headers, challenge_id, action_code)
    assert changed.status_code == 200
    assert changed.json()["sign_in_required"] is True
    assert client.get("/api/me", headers=headers).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": initial}).status_code == 401
    fresh = begin(client, "admin", replacement)["challenge_id"]
    new_session = verify(client, fresh, mail(client, fresh).json()["code"]).json()
    assert not new_session.get("must_change_password")
    full_headers = {"Authorization": "Bearer " + new_session["access_token"]}
    assert client.get("/api/auth/sessions", headers=full_headers).status_code == 200
