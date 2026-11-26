"""Optional lab clients require explicit credentials and never print them."""
import pytest
from tests.acceptance_helpers import ROOT  # noqa: F401: expose the repository tools package


class ReachedLoginRequest(Exception):
    pass


class LoginProbe:
    def __init__(self):
        self.requests = []

    def post(self, path, *, json):
        self.requests.append((path, json))
        raise ReachedLoginRequest()


def invoke(kind, probe, user):
    if kind == "capture":
        from tools.capture_http import session
        session(probe)
    elif kind == "gateway":
        from tools.gateway_compare import Bank
        client = Bank.__new__(Bank)
        client.http, client.tokens = probe, {}
        client.login(user)
    else:
        from tools.live_attack.run import login
        login(probe, None, user)


CASES = [("capture", "alice"), ("gateway", "alice"), ("gateway", "admin"),
         ("live", "alice"), ("live", "admin")]


@pytest.mark.parametrize("kind,user", CASES)
def test_lab_helper_has_no_baked_password_fallback(monkeypatch, kind, user):
    key = "NOVABANK_" + user.upper() + "_PASSWORD"
    monkeypatch.delenv(key, raising=False)
    probe = LoginProbe()
    with pytest.raises(RuntimeError, match=key):
        invoke(kind, probe, user)
    assert probe.requests == []


@pytest.mark.parametrize("kind,user", CASES)
def test_lab_helper_uses_private_configuration_without_printing_it(monkeypatch, capsys, kind, user):
    placeholder = "<SYNTHETIC_PASSWORD>"
    monkeypatch.setenv("NOVABANK_" + user.upper() + "_PASSWORD", placeholder)
    probe = LoginProbe()
    with pytest.raises(ReachedLoginRequest):
        invoke(kind, probe, user)
    assert probe.requests == [("/api/auth/login", {"username": user, "password": placeholder})]
    captured = capsys.readouterr()
    assert placeholder not in captured.out + captured.err
