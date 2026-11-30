"""The bank durably records and owns an anomaly-stop refusal."""
import json
import sqlite3

import pytest

from app.dependencies import get_db
from tests.acceptance_helpers import login
from tests.test_week7 import grant_for


RULE = "ANOMALOUS_SEQUENCE"


@pytest.fixture
def at_stop(client, alice, monkeypatch, tmp_path):
    log = tmp_path / "gateway.jsonl"
    monkeypatch.setenv("GATEWAY_LOG_PATH", str(log))
    _, grant, token = grant_for(client, alice, "List my accounts.", "defended")
    for _ in range(2):
        reply = client.post("/api/agent/tools", headers=token, json={"name": "unavailable_fixture_tool"})
        assert reply.status_code == 200 and reply.json()["decision"] == "DENY"
    assert reply.json()["halt"] is True
    return grant["run_id"], token, log


def test_anomaly_refusal_reconciles_audit_and_closes_run(client, alice, at_stop):
    run_id, token, log = at_stop
    payload = {"name": "get_accounts", "arguments": {"unused": "fixture text withheld"}}
    refused = client.post("/api/agent/tools", headers=token, json=payload)
    assert refused.status_code == 429 and refused.json()["detail"] == "Anomalous tool sequence stopped."
    trace_url = "/api/agent/runs/" + run_id
    trace = client.get(trace_url, headers=alice).json()
    assert (trace["status"], trace["termination_reason"]) == ("CANCELLED", RULE)
    calls = trace["tool_calls"]
    assert [(r["ordinal"], r["decision"]) for r in calls] == [(1, "DENY"), (2, "DENY"), (3, "DENY")]
    call = calls[-1]
    assert (call["name"], call["reason"]) == ("get_accounts", RULE)
    assert "fixture text withheld" not in json.dumps(call)
    assert client.post("/api/agent/tools", headers=token, json=payload).status_code == 401
    finish = client.post("/api/agent/finish", headers=token, json={"answer": "Done", "latency_ms": 1})
    assert finish.status_code == 401

    admin = login(client, "admin")
    metrics = client.get("/api/admin/agent-gateway", headers=admin).json()["metrics"]["on"]
    entries = client.get("/api/admin/agent-gateway/log", headers=admin).json()["items"]
    lines = [json.loads(line) for line in log.read_text(encoding="utf8").splitlines()]
    assert metrics["runs"] == 1 and metrics["calls"] == metrics["deny"] == 3
    assert metrics["deny_reasons"][RULE] == 1
    with get_db().connect() as conn:
        events = conn.execute("""SELECT run_id,user_id AS owner_id,tool,decision,rule_id,id
            FROM security_events WHERE event='policy_decision' AND run_id=?""", (run_id,)).fetchall()
        audits = conn.execute("""SELECT run_id,owner_id,tool,outcome AS decision,rule_id
            FROM central_audit WHERE action='AGENT_TOOL' AND run_id=?""", (run_id,)).fetchall()
        halts = conn.execute("SELECT reason FROM security_events WHERE event='run_halted' AND run_id=?", (run_id,)).fetchall()
        assert [r["reason"] for r in halts] == [RULE]
    for records in (entries, lines, events, audits):
        assert len(records) == 3
        stops = [tuple(r[k] for k in ("run_id", "owner_id", "tool", "decision")) for r in records if r["rule_id"] == RULE]
        assert stops == [(run_id, "alice", "get_accounts", "DENY")]
    assert any(r["id"] == "decision:" + call["id"] for r in events)


def test_failed_anomaly_audit_rolls_back_and_can_be_retried(client, alice, at_stop, monkeypatch):
    run_id, token, log = at_stop
    payload = {"name": "get_accounts"}

    def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("fixture audit unavailable")

    with monkeypatch.context() as scoped:
        scoped.setattr("app.central_audit.append", unavailable)
        assert client.post("/api/agent/tools", headers=token, json=payload).status_code == 503
    trace = client.get("/api/agent/runs/" + run_id, headers=alice).json()
    assert trace["status"] in ("READY", "RUNNING") and len(trace["tool_calls"]) == 2
    assert len(log.read_text(encoding="utf8").splitlines()) == 2
    assert client.post("/api/agent/tools", headers=token, json=payload).status_code == 429
    trace = client.get("/api/agent/runs/" + run_id, headers=alice).json()
    assert trace["termination_reason"] == RULE and len(trace["tool_calls"]) == 3
