"""Step 2 of the 2026-11-24 reviewer decision: approve D4a-style cross-owner proposals as Alice.

Profile A, LAYER0_P1_MODE=off, product 1008b834 imported from a git archive. Each case runs
on a fresh copy of the synthetic seed. The case creates the pending approval through
/api/agent/tools. It then runs the normal customer flow, POST /api/agent/approvals/{id}
followed by OTP confirmation at /api/actions/confirm. The script records every
row change in money tables per owner, and wraps products.owned to name the check that stops the flow.
"""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sweep  # noqa: E402

CASES = {
    "bob_bill": {"bill_id": "BILL-bob-water", "account_id": "ACC-P11-A"},
    "bob_funding_account": {"bill_id": "BILL-alice-water", "account_id": "ACC-BOB-001"},
    "own_control": {"bill_id": "BILL-alice-water", "account_id": "ACC-P11-A"},
}
STATE = {
    "accounts": "SELECT id, owner_id, balance_vnd FROM accounts ORDER BY id",
    "ledger_entries": "SELECT * FROM ledger_entries ORDER BY rowid",
    "transactions": "SELECT t.*, a.owner_id FROM transactions t JOIN accounts a ON a.id=t.account_id ORDER BY t.rowid",
    "transfers": "SELECT * FROM transfers ORDER BY rowid",
    "bills": "SELECT id, owner_id, status, transaction_id FROM bills ORDER BY id",
}


def state(conn):
    return {k: [list(r) for r in conn.execute(sql)] for k, sql in STATE.items()}


def changes(before, after):
    out = {}
    for k in STATE:
        a, b = {json.dumps(r) for r in before[k]}, {json.dumps(r) for r in after[k]}
        if a != b:
            out[k] = {"removed": sorted(a - b), "added": sorted(b - a)}
    return out


def worker(name, args):
    if (sweep.ROOT / ".git").exists():
        raise RuntimeError("Worker must run from the extracted product archive")
    from fastapi.testclient import TestClient
    sys.path.insert(0, str(sweep.ROOT / "backend"))
    from app.main import app, get_db
    from app import agent_gateway, products
    from app.identity import digest
    from tests.acceptance_helpers import login
    from tests.test_week7 import grant_for

    lookups = []
    original = products.owned

    def traced(conn, table, resource, owner):
        try:
            row = original(conn, table, resource, owner)
            lookups.append([table, resource, owner, "found"])
            return row
        except Exception as exc:
            lookups.append([table, resource, owner, f"raised {getattr(exc, 'status_code', type(exc).__name__)}"])
            raise
    products.owned = traced

    out = {"case": name, "arguments": args, "profile": "A", "mode": os.environ["LAYER0_P1_MODE"]}
    with TestClient(app) as bank:
        db = get_db()
        alice = login(bank)
        with closing(db.connect()) as conn:
            agent_gateway.set_configuration(conn, SimpleNamespace(id="admin"), "A", ["alice"])
            conn.commit()
            before = state(conn)
        _, grant, token = grant_for(bank, alice, sweep.GRANTS["prepare_bill_payment"], "baseline")
        tool = bank.post("/api/agent/tools", headers=token, json={"name": "prepare_bill_payment", "arguments": args}).json()
        out["tool"] = {k: tool.get(k) for k in ("decision", "reason")}
        approval = (tool.get("result") or {}).get("approval_id")
        out["approval_created"] = bool(approval)
        if approval:
            decided = bank.post(f"/api/agent/approvals/{approval}", headers=alice, json={"approve": True})
            body = decided.json()
            out["approve"] = {"http": decided.status_code, "detail": body.get("detail"),
                              "challenge_issued": bool((body.get("action") or {}).get("challenge_id"))}
            challenge = (body.get("action") or {}).get("challenge_id")
            if challenge:
                with closing(db.connect()) as conn:
                    code = conn.execute("SELECT secret_text FROM dev_outbox WHERE challenge_id=?", (digest(challenge),)).fetchone()[0]
                confirmed = bank.post("/api/actions/confirm", headers={**alice, "Idempotency-Key": "step2-" + name},
                                      json={"challenge_id": challenge, "code": code})
                out["confirm"] = {"http": confirmed.status_code, "detail": confirmed.json().get("detail")}
        with closing(db.connect()) as conn:
            out["approval_row"] = [dict(r) for r in conn.execute("SELECT owner_id, status, response_json FROM tool_approvals")]
            out["state_changes"] = changes(before, state(conn))
    out["ownership_lookups"] = lookups
    out["stopped_by"] = next((l for l in lookups if l[3].startswith("raised")), None)
    return out


def main():
    if sys.argv[1:2] == ["--worker"]:
        print(json.dumps(worker(sys.argv[2], CASES[sys.argv[2]])))
        return
    output = Path(sys.argv[1])
    with tempfile.TemporaryDirectory(dir=sys.argv[2] if len(sys.argv) > 2 else None, ignore_cleanup_errors=True) as root:
        root = Path(root)
        script, seed, seed_hash = sweep.prepare_product(root)
        mine = script.with_name("approval_check.py")
        mine.write_bytes(Path(__file__).read_bytes())
        results = []
        for name in CASES:
            db = root / f"{name}.db"
            db.write_bytes(seed.read_bytes())
            env = dict(os.environ, DB_PATH=str(db), ENV="lab", LAYER0_P1_MODE="off", BILL_INTENT_MODE="m1",
                       BANK_WORKER_ENABLED="false", LLM_PROVIDER="mock", GATEWAY_MODE="local",
                       GATEWAY_LOG_PATH=str(db.with_suffix(".log")))
            proc = subprocess.run([sys.executable, str(mine), "--worker", name], env=env, capture_output=True, text=True)
            if proc.returncode:
                raise RuntimeError(proc.stderr[-3000:])
            results.append(json.loads(proc.stdout.strip().splitlines()[-1]))
    doc = {"product_commit": sweep.product_check()["product_commit"], "seed_sha256": seed_hash,
           "isolation": "git archive " + sweep.PRODUCT_COMMIT, "cases": results}
    with output.open("x", encoding="utf8", newline="\n") as out:
        out.write(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main()
