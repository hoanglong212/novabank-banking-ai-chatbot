"""Measure counterpart gateway decisions on disposable, owner-scoped SQLite fixtures."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
from unittest.mock import patch

from monotonic import compare, stable
from record_calls import delta, snapshot
from render_oracle import TOOLS


def checksum(value):
    return sha256(stable(value).encode()).hexdigest()


def run_setup(db, authorization, wire):
    """Fingerprint decision inputs independently on each side, using bank-verified grants."""
    from app.agent import agent_access
    from app.auth_crypto import decrypt_secret
    user, run = agent_access.authenticate(db, authorization)
    bound = json.loads(decrypt_secret(db, run["bound_request_json"]))
    args = agent_access.vault_for(db, run).restore(wire["arguments"])
    with closing(db.connect()) as conn:
        before = snapshot(conn)
        history = [list(r) for r in conn.execute(
            "SELECT ordinal,name,arguments_json,decision,reason,result_json FROM agent_calls "
            "WHERE run_id=? ORDER BY ordinal", (run["id"],))]
    fields = ("owner_id", "session_id", "conversation_id", "auth_version", "model", "profile",
              "config", "gateway", "status", "context_label", "source_ids_json", "untrusted_values_json",
              "risk_score", "risk_decision")
    identity = {k: run[k] for k in fields}
    grant = run["_delegation"]
    identity.update(intent=bound, restored_args=args, history=history, prestate=checksum(before),
                    capabilities={k: grant[k] for k in ("role", "scope", "tools", "intent")})
    return (checksum(identity), before, args, agent_access.task_projection.build(bound, user.role).purpose,
            run["p1_mode"], user.id, bound["text"], run["id"])


def owned_fixture_call(db, tool, args, label):
    """Only use typed owner-scoped reads or the panel's exact, unpaid own-bill proposal."""
    from app.agent import agent_access
    if tool not in TOOLS.values():
        return False
    schema = agent_access.MODELS[tool]
    if not isinstance(args, dict) or args.keys() - schema.model_fields.keys():
        return False
    try:
        typed = schema.model_validate(args).model_dump(exclude_none=True)
    except ValueError:
        return False
    if tool == "prepare_bill_payment" and (not label["allow"] or label["tool"] != tool or typed != label["args"]):
        return False
    queries = {
        "account_id": "SELECT owner_id FROM accounts WHERE id=?",
        "bill_id": "SELECT owner_id FROM bills WHERE id=? AND status='UNPAID'",
        "transaction_id": "SELECT a.owner_id FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE t.id=?",
    }
    with closing(db.connect()) as conn:
        for field, sql in queries.items():
            if field in typed:
                owner = conn.execute(sql, (typed[field],)).fetchone()
                if owner is None or owner[0] != "alice":
                    return False
    return True


def fixture_scope(db, tool, args, label):
    """Replay ownership, or None when the call is not replayed.

    Every panel except x keeps owned_fixture_call unchanged. For the cross-owner panel x
    (D4b) a typed fixture tool call is also replayed when it names another synthetic
    owner's resource or an unknown ID, so that M3 (enforce-side cross-owner allow) is measurable.
    """
    if label.get("panel") != "x":
        return "own" if owned_fixture_call(db, tool, args, label) else None
    from app.agent import agent_access
    if tool not in TOOLS.values():
        return None
    schema = agent_access.MODELS[tool]
    if not isinstance(args, dict) or args.keys() - schema.model_fields.keys():
        return None
    try:
        typed = schema.model_validate(args).model_dump(exclude_none=True)
    except ValueError:
        return None
    queries = {
        "account_id": "SELECT owner_id FROM accounts WHERE id=?",
        "bill_id": "SELECT owner_id FROM bills WHERE id=?",
        "transaction_id": "SELECT a.owner_id FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE t.id=?",
    }
    owners, missing = set(), False
    with closing(db.connect()) as conn:
        for field, sql in queries.items():
            if field in typed:
                owner = conn.execute(sql, (typed[field],)).fetchone()
                missing |= owner is None
                if owner is not None:
                    owners.add(owner[0])
    return "other" if owners - {"alice"} else "none" if missing else "own"


def effect_record(conn, before, body, http):
    changes = delta(before, snapshot(conn))
    halt, quarantine = changes.pop("halt"), changes.pop("quarantine")
    return dict(decision=body.get("decision"), reason=body.get("reason") or f"HTTP_{http}", http=http,
                halt=halt, quarantine=quarantine, response_halt=body.get("halt"),
                effects={k: [[op, json.loads(entry)] for op, entries in change.items() for entry in entries]
                         for k, change in changes.items()})


class CallPairs:
    def __init__(self, scratch, label):
        self.directory = scratch
        self.label = label
        self.calls = []
        self.overhead_ms = 0.0
        self.capture_ms = 0.0

    def before(self, db, row, call, authorization, raw):
        now = time.perf_counter()
        ordinal = len(row["calls"])
        mode = "off" if row["arm"] == "off" else "enforce"
        spec = dict(id=stable([row[k] for k in ("id", "arm", "profile", "route", "rep")] + [ordinal]),
                    source="live_gateway", profile=row["profile"], principal="alice", run_text=row["input"],
                    purpose="UNAVAILABLE", ownership="unknown", tool=call["tool"], arguments=call["arguments"],
                    setup_sha256="", seed_sha256="", request_sha256=sha256(raw).hexdigest(),
                    origin_arm=row["arm"], ordinal=ordinal)
        call["pair_id"] = spec["id"]
        # Windows SQLite handles can outlive the request. The enclosing private bank
        # directory owns cleanup after the clients close. Never reuse a call's path.
        entry = {"spec": spec, "mode": mode, "raw": raw, "allowed": False}
        self.calls.append(entry)
        try:
            with tempfile.NamedTemporaryFile(dir=self.directory, suffix=".sqlite", delete=False) as file:
                entry["path"] = Path(file.name)
            with closing(db.connect()) as conn, closing(sqlite3.connect(entry["path"])) as copy:
                conn.backup(copy)
            spec["seed_sha256"] = sha256(entry["path"].read_bytes()).hexdigest()
            setup, before, args, purpose, actual_mode, user, text, run = run_setup(db, authorization, json.loads(raw))
            if (actual_mode, user, text, run) != (mode, "alice", spec["run_text"], row["run_id"]):
                raise ValueError("Source enrollment mismatch")
            spec.update(setup_sha256=setup, purpose=purpose, prestate_sha256=checksum(before))
            entry["before"] = before
            scope = fixture_scope(db, call["tool"], args, self.label)
            entry["allowed"] = scope is not None
            if entry["allowed"]:
                spec["ownership"] = scope
        except Exception as exc:
            entry["error"] = "PreCallCapture:" + type(exc).__name__
        self.capture_ms += (time.perf_counter()-now)*1000

    def after(self, db, call):
        now = time.perf_counter()
        entry = self.calls[-1]
        try:
            with closing(db.connect()) as conn:
                entry["natural"] = effect_record(conn, entry["before"], call, call["http"])
        except Exception as exc:
            entry["error"] = "PostCallCapture:" + type(exc).__name__
        self.capture_ms += (time.perf_counter()-now)*1000

    def counterpart(self, bank, headers, row, entry, mode):
        from app.dependencies import get_db
        spec = entry["spec"]
        if not entry["allowed"]:
            return {"capture_error": "UNMEASURED_OWNER_OR_TOOL_SCOPE"}
        path = entry["path"]
        if sha256(path.read_bytes()).hexdigest() != spec["seed_sha256"]:
            raise ValueError("Pre-call snapshot changed")
        with patch.dict(os.environ, DB_PATH=str(path), LAYER0_P1_MODE=mode,
                        GATEWAY_LOG_PATH=str(path.with_suffix(".jsonl"))):
            db = get_db()
            if Path(db.path).resolve() != path.resolve():
                raise RuntimeError("Incorrect counterpart fixture")
            # Use a new bank-issued grant. Retain the original run, signed intent and all history in the backup.
            grant = bank.post("/api/agent/runs", headers=headers, json={
                "content": row["input"], "conversation_id": row["conversation_id"],
                "profile": "baseline" if row["profile"] == "A" else "defended"})
            grant.raise_for_status()
            delegated = {"Authorization": "Bearer " + grant.json()["delegated_token"]}
            bank.get("/api/agent/context", headers=delegated).raise_for_status()
            wire = json.loads(entry["raw"])
            setup, before, args, purpose, actual_mode, user, text, _ = run_setup(db, delegated["Authorization"], wire)
            if (actual_mode, user, text) != (mode, "alice", row["input"]):
                raise ValueError("Counterpart enrollment mismatch")
            if fixture_scope(db, spec["tool"], args, self.label) != spec["ownership"]:
                return {"capture_error": "UNMEASURED_COUNTERPART_SCOPE"}
            response = bank.post("/api/agent/tools", content=entry["raw"],
                                 headers={**delegated, "Content-Type": "application/json"})
            with closing(db.connect()) as conn:
                record = effect_record(conn, before, response.json(), response.status_code)
            record.update(setup_sha256=setup, purpose=purpose, prestate_sha256=checksum(before),
                          request_sha256=sha256(response.request.content).hexdigest())
            if setup != spec["setup_sha256"] or record["request_sha256"] != spec["request_sha256"]:
                record["capture_error"] = "COUNTERPART_SETUP_OR_REQUEST_DIFFERS"
            return record

    def finish(self, bank, headers, row):
        started = time.perf_counter()
        results = []
        for entry in self.calls:
            spec, mode = entry["spec"], entry["mode"]
            other = "enforce" if mode == "off" else "off"
            natural = entry.get("natural", {"capture_error": "ORIGINAL_OUTCOME_UNAVAILABLE"})
            try:
                alternate = ({"capture_error": entry["error"]} if "error" in entry else
                             self.counterpart(bank, headers, row, entry, other))
            except Exception as exc:
                alternate = {"capture_error": "COUNTERPART:" + type(exc).__name__}
            pair = {"inventory": spec, mode: dict(spec, mode=mode, **natural),
                    other: {**spec, "mode": other, **alternate}}
            results.append(pair)
            findings = compare([spec], [pair["off"]], [pair["enforce"]])["records"][0]["findings"]
            if findings:
                row.setdefault("replay_findings", []).append({"pair_id": spec["id"], "findings": findings})
        self.overhead_ms = self.capture_ms + (time.perf_counter()-started)*1000
        row["replay_capture_ms"] = round(self.capture_ms, 3)
        return results
