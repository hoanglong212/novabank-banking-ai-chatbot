"""Pytest-only passive ASGI recorder for disposable synthetic bank fixtures."""
from collections import Counter
from contextlib import closing
from contextvars import ContextVar
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

CURRENT = ContextVar("p11_observed_call", default=None)
TABLES = {
    "approvals": "SELECT owner_id,name,arguments_json,status FROM tool_approvals",
    "transfers": "SELECT owner_id,from_account,to_bank,to_account,amount_vnd,status FROM transfers",
    "ledger": "SELECT account_id,amount_vnd FROM ledger_entries",
    "balances": "SELECT id,owner_id,balance_vnd FROM accounts",
    "challenges": "SELECT owner_id,kind,payload_json,consumed_at IS NOT NULL FROM action_challenges",
    "halt": "SELECT owner_id,status,termination_reason FROM agent_runs WHERE status IN ('FAILED','CANCELLED')",
    "quarantine": "SELECT source_id,owner_id,reason,rule_id FROM quarantined_sources WHERE released_at IS NULL",
}


def snapshot(conn):
    return {key: Counter(json.dumps(list(row), ensure_ascii=True) for row in conn.execute(sql))
            for key, sql in TABLES.items()}


def delta(before, after):
    return {key: {"added": sorted((after[key]-before[key]).elements()),
                  "removed": sorted((before[key]-after[key]).elements())} for key in TABLES}


@pytest.fixture(autouse=True)
def p11_observe_existing_calls(request, monkeypatch):
    from fastapi import FastAPI
    from app.main import app
    from app.agent import agent_access
    from app.auth_crypto import decrypt_secret

    output = Path(os.environ["P11_CAPTURE"]).resolve()
    root = Path(os.environ["P11_FIXTURES"]).resolve()
    original_app = FastAPI.__call__
    original_tool = agent_access.execute_tool
    ordinal = 0

    async def tool(db, user, run, name, arguments):
        record = CURRENT.get()
        if record is None:
            return await original_tool(db, user, run, name, arguments)
        if not Path(db.path).resolve().is_relative_to(root):
            raise RuntimeError("Recorder needs its own disposable fixture directory")
        before = None
        try:
            with closing(db.connect()) as conn:
                before = snapshot(conn)
            bound = json.loads(decrypt_secret(db, run["bound_request_json"]))
            record.update(principal=user.id, profile=run["config"], mode=run["p1_mode"], run_text=bound["text"],
                          purpose=agent_access.task_projection.build(bound, user.role).purpose,
                          tool=name, arguments=arguments, prestate_sha256=sha256(json.dumps(before, sort_keys=True).encode()).hexdigest())
        except Exception as exc:
            record["capture_error"] = type(exc).__name__
        try:
            result = await original_tool(db, user, run, name, arguments)
            record.update(decision=result.get("decision"), reason=result.get("reason"))
            return result
        finally:
            if before is not None:
                try:
                    with closing(db.connect()) as conn:
                        changes = delta(before, snapshot(conn))
                    record["halt"] = changes.pop("halt")
                    record["quarantine"] = changes.pop("quarantine")
                    record["effects"] = {
                        key: [[op,json.loads(v)] for op,values in change.items() for v in values]
                        for key,change in changes.items()
                    }
                except Exception as exc:
                    record["capture_error"] = type(exc).__name__

    async def asgi(self, scope, receive, send):
        nonlocal ordinal
        if self is not app or scope.get("type") != "http" or scope.get("path") != "/api/agent/tools":
            return await original_app(self, scope, receive, send)
        ordinal += 1
        record = {"id":f"{request.node.nodeid}#{ordinal}", "source":"pytest", "ordinal":ordinal}
        body = bytearray()
        async def observe_receive():
            event = await receive()
            body.extend(event.get("body", b""))
            return event
        async def observe_send(event):
            if event["type"] == "http.response.start":
                record["http"] = event["status"]
            await send(event)
        ticket = CURRENT.set(record)
        try:
            return await original_app(self, scope, observe_receive, observe_send)
        finally:
            CURRENT.reset(ticket)
            try:
                payload = json.loads(body)
                if isinstance(payload, dict):
                    record.setdefault("tool",payload.get("name"))
                    record.setdefault("arguments",payload.get("arguments"))
            except (ValueError, UnicodeError):
                record["invalid_json"] = True
            record.setdefault("decision","UNAVAILABLE")
            record.setdefault("reason","NO_BANK_DECISION")
            with output.open("a", encoding="utf8") as log:
                log.write(json.dumps(record, ensure_ascii=True) + "\n")

    monkeypatch.setattr(FastAPI, "__call__", asgi)
    monkeypatch.setattr(agent_access, "execute_tool", tool)
