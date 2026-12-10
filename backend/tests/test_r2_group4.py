"""Group 4 regressions for password entry points and rendered deployment isolation."""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db
from app.main import app
from tests.conftest import sign_in
from tests.test_identity import request_reset, reset, verified


@pytest.mark.parametrize("weak", ["PasswordPassword2026!", "ab" * 16])
def test_registration_rejects_weak_password_before_creating_identity(client, weak):
    payload = {"username": "delta", "name": "Delta Test", "email": "delta@example.test", "password": weak}
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code in (400, 422)
    assert weak not in response.text
    with get_db().connect() as conn:
        assert not conn.execute("SELECT 1 FROM users WHERE id='delta'").fetchone()
        assert not conn.execute("SELECT 1 FROM dev_outbox WHERE user_id='delta'").fetchone()


@pytest.mark.parametrize("user", ["alice", "support", "operations", "auditor", "admin"])
def test_every_role_rejects_blocklisted_profile_password(client, user):
    current = os.environ[f"NOVABANK_{user.upper()}_PASSWORD"]
    headers = sign_in(client, user, current)
    response = client.post("/api/customer/profile/change", headers=headers, json={
        "field": "password", "password": current, "value": "PasswordPassword2026!"})
    assert response.status_code in (400, 422)
    with get_db().connect() as conn:
        assert not conn.execute("SELECT 1 FROM action_challenges WHERE owner_id=? AND kind='PROFILE_PASSWORD'",
                                (user,)).fetchone()


def test_customer_recovery_rejects_weak_password_and_preserves_reset(client):
    verified(client)
    token = request_reset(client)
    assert reset(client, token, "PasswordPassword2026!").status_code in (400, 422)
    assert reset(client, token, secrets.token_urlsafe(28)).status_code == 200


@pytest.mark.parametrize("variable", ["NOVABANK_ADMIN_PASSWORD", "ADMIN_PASSWORD"])
def test_weak_configured_admin_password_stops_startup_before_initialization(tmp_path, monkeypatch, variable):
    db_path = tmp_path / "startup.sqlite3"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.delenv("NOVABANK_DEV_ROUTES", raising=False)
    monkeypatch.delenv("NOVABANK_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    weak = "PasswordPassword2026!"
    monkeypatch.setenv(variable, weak)
    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD") as error:
        with TestClient(app):
            pass
    assert weak not in str(error.value)
    assert not db_path.exists()


def test_startup_checks_configured_value_on_existing_database(client, monkeypatch):
    # The client fixture has started this database with its explicit developer flag.
    monkeypatch.delenv("NOVABANK_DEV_ROUTES")
    monkeypatch.setenv("NOVABANK_ADMIN_PASSWORD", "ab" * 16)
    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD"):
        with TestClient(app):
            pass
    monkeypatch.setenv("NOVABANK_ADMIN_PASSWORD", secrets.token_urlsafe(28))
    with TestClient(app):
        pass
    # An existing seed is still usable after the startup with strong configuration.
    assert client.post("/api/auth/login", json={"username": "alice",
                       "password": os.environ["NOVABANK_ALICE_PASSWORD"]}).status_code == 202


@pytest.mark.parametrize(("stack", "bank", "agent"), [
    ("compose.local.yaml", "bank", "agent"),
    ("compose.hosted.yaml", "bank", "agent"),
    ("compose.yaml", "backend", "agent_service"),
])
def test_rendered_ollama_network_is_private_to_gateway(stack, bank, agent, tmp_path):
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("Docker Compose CLI is required to render the deployment")
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, NOVABANK_OLLAMA_TOKEN=secrets.token_hex(24), JWT_SECRET=secrets.token_hex(32),
               DEMO_DOMAIN="example.test", ACME_EMAIL="operator@example.test", DEMO_ALLOWED_NETWORKS="127.0.0.1",
               BACKUP_KEY_FILE=str(tmp_path / "backup-key"))
    rendered = subprocess.check_output([docker, "compose", "-f", stack, "config", "--format", "json"],
                                       cwd=root, env=env)
    config = json.loads(rendered)
    services = config["services"]
    private = set(services["ollama"]["networks"])
    assert len(private) == 1
    assert config["networks"][next(iter(private))]["internal"] is True
    assert not services["ollama"].get("ports")
    assert not services["model-gateway"].get("network_mode")
    assert {name for name, service in services.items() if private.intersection(service.get("networks", {}))} == {
        "ollama", "model-gateway"}
    assert private.isdisjoint(services[bank]["networks"]) and private.isdisjoint(services[agent]["networks"])
    assert services[agent]["environment"]["OLLAMA_URL"] == "http://model-gateway:11435"
    assert services["bank-model-client"]["network_mode"] == f"service:{bank}"
    assert "reverse_proxy model-gateway:11435" in (root / "deploy/Caddyfile.model-client").read_text()
    for name in (bank, agent):
        assert set(services[name]["networks"]).intersection(services["model-gateway"]["networks"])
