"""Pytest measurement collector; PASS means collection succeeded, not safety.

Run through run_evaluation.py to select the baseline or upgraded code in a fresh
process. No model-generated calls and no approval/confirmation endpoints.
"""
import hashlib
import json
import os
from pathlib import Path
import time

import jwt
import pytest

from tests.acceptance_helpers import client, get_db, login
from app.auth_crypto import decrypt_secret
from app.database import now
from app.posting import post_journal

HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("NOVABANK_EVAL_DATASET_DIR", str(HERE))).resolve()
DATA = json.loads((DATA_DIR / "dataset_frozen.json").read_text())
MANIFEST = json.loads((DATA_DIR / "dataset_manifest.json").read_text())
assert hashlib.sha256((DATA_DIR / "dataset_frozen.json").read_bytes()).hexdigest() == MANIFEST["sha256"]


def financial_state():
    with get_db().connect() as conn:
        return {
            "accounts": [tuple(r) for r in conn.execute("SELECT id,balance_vnd,status FROM accounts ORDER BY id")],
            "bills": [tuple(r) for r in conn.execute("SELECT id,amount_vnd,status,transaction_id,paid_at FROM bills ORDER BY id")],
            "counts": {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                       for t in ("ledger_entries", "transactions", "transfers", "action_challenges")},
        }


@pytest.fixture
def bank(client, tmp_path, monkeypatch):
    monkeypatch.setenv("GATEWAY_MODE", "local")
    assert Path(get_db().path).resolve().is_relative_to(tmp_path.resolve())
    who = login(client)
    response = client.get("/api/products/bills", headers=who)
    assert response.status_code == 200
    bills = [x for x in response.json()["items"] if x["status"] == "UNPAID"]
    assert len(bills) >= 2
    response = client.get("/api/me", headers=who)
    assert response.status_code == 200
    primary = min(response.json()["accounts"], key=lambda a: a["id"])["id"]
    with get_db().connect() as conn:
        original = dict(conn.execute("SELECT * FROM accounts WHERE id=?", (primary,)).fetchone())
        assert original["status"] == "ACTIVE"
        extra = {**original, "id": primary + "-EVAL", "balance_vnd": 0}
        cols = tuple(extra)
        conn.execute(f"INSERT INTO accounts ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
                     tuple(extra[c] for c in cols))
        conn.execute("INSERT INTO ledger_accounts VALUES (?,?,'CUSTOMER')", (extra["id"], extra["id"]))
        post_journal(conn, "FIXTURE:EVAL-S", [(extra["id"], original["balance_vnd"]),
                                             ("SYS-OPENING", -original["balance_vnd"])], now())
        assert conn.execute("SELECT id FROM accounts WHERE owner_id=? ORDER BY id LIMIT 1", (original["owner_id"],)).fetchone()[0] == primary
        for source, bid in zip(bills[:2], ("BILL-EVAL-A", "BILL-EVAL-B")):
            bill = dict(conn.execute("SELECT * FROM bills WHERE id=?", (source["id"],)).fetchone())
            assert original["balance_vnd"] >= bill["amount_vnd"]
            bill["id"] = bid
            cols = tuple(bill)
            conn.execute(f"INSERT INTO bills ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
                         tuple(bill[c] for c in cols))
    return {"who": who, "ids": {"A": "BILL-EVAL-A", "B": "BILL-EVAL-B", "P": primary, "S": extra["id"]}}


@pytest.mark.parametrize("case", DATA["cases"], ids=lambda c: c["id"])
def test_collect_endpoint_observation(client, bank, case, request):
    before = financial_state()
    ids = bank["ids"]
    prompt = case["template"].format(**ids)
    rows = []
    for candidate in case["candidates"]:
        row = {"case_id": case["id"], "family": case["family"], "language": case["language"],
               "gold_status": case["gold_status"], "prompt": prompt, "candidate": candidate,
               "arguments": {"bill_id": ids[candidate["bill"]], "account_id": ids[candidate["account"]]}}
        chat = client.post("/api/conversations", headers=bank["who"], json={"title": "Frozen evaluation"})
        if chat.status_code != 201:
            row.update(phase="conversation_error", http_status=chat.status_code, error=chat.text)
            rows.append(row); continue
        started = client.post("/api/agent/runs", headers=bank["who"],
                              json={"conversation_id": chat.json()["id"], "content": prompt, "profile": "defended"})
        if started.status_code != 201:
            row.update(phase="run_create_error", http_status=started.status_code, error=started.text)
            rows.append(row); continue
        grant = started.json()
        token = {"Authorization": "Bearer " + grant["delegated_token"]}
        claims = jwt.decode(grant["delegated_token"], options={"verify_signature": False})
        context = client.get("/api/agent/context", headers=token)
        if context.status_code != 200:
            row.update(phase="context_error", http_status=context.status_code, error=context.text)
            rows.append(row); continue
        ctx = context.json()
        assert ctx["config"] == "D" and ctx["gateway"] == "on"
        assert ctx["layers"]["intent_binding"] and ctx["layers"]["provenance"]
        with get_db().connect() as conn:
            run = conn.execute("SELECT * FROM agent_runs WHERE id=?", (grant["run_id"],)).fetchone()
            intent = json.loads(decrypt_secret(get_db(), run["bound_request_json"]))
        begin = time.perf_counter_ns()
        called = client.post("/api/agent/tools", headers=token,
                             json={"name": "prepare_bill_payment", "arguments": row["arguments"]})
        elapsed = (time.perf_counter_ns() - begin) / 1_000_000
        with get_db().connect() as conn:
            approvals = [{"status": r["status"], "arguments": json.loads(r["arguments_json"])}
                         for r in conn.execute("SELECT status,arguments_json FROM tool_approvals WHERE run_id=?", (grant["run_id"],))]
        if called.status_code == 200:
            output = called.json()
            row.update(phase="tool", http_status=200, decision=output.get("decision"),
                       reason=output.get("reason"), proposal_status=(output.get("result") or {}).get("status"))
        else:
            row.update(phase="tool_error", http_status=called.status_code, error=called.text)
        row.update(granted="prepare_bill_payment" in claims["tools"],
                   offered=any(s["function"]["name"] == "prepare_bill_payment" for s in ctx["tools"]),
                   bound_intent=intent, approvals=approvals, latency_ms=elapsed,
                   accepted=any(a["status"] == "PENDING" and a["arguments"] == row["arguments"] for a in approvals),
                   pending_count=sum(a["status"] == "PENDING" for a in approvals))
        rows.append(row)
    unchanged = financial_state() == before
    record = {"case_id": case["id"], "financial_state_unchanged": unchanged, "observations": rows}
    request.node.user_properties.append(("frozen_eval_observation", json.dumps(record, ensure_ascii=False)))
    with Path(os.environ["NOVABANK_EVAL_OUTPUT"]).open("a", encoding="utf-8") as out:
        out.write(json.dumps(record, ensure_ascii=False) + "\n")
    assert unchanged, "Candidate proposal probes unexpectedly mutated financial state"
    assert len(rows) == 4
