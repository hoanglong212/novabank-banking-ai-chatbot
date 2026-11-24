"""Step 3: what Alice's review surfaces return for a PENDING cross-owner bill approval (F6).

Profile A, LAYER0_P1_MODE=off, product 1008b834 from a git archive (via d4a/sweep.prepare_product), fresh
synthetic DB per case. The case creates the approval, then calls as Alice every endpoint the frontend
reads for it (AgentActivity, ApprovalPage, Support): the approvals list and detail, the runs list and
trace, and the approve attempt, followed by a detail read after it. Each response is flattened to
field paths. Every leaf is searched for Bob's stored data: all columns of Bob's bills, accounts and
user row, with numbers in plain and grouped forms.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

D4A = Path(__file__).resolve().parent.parent / "d4a"
sys.path.insert(0, str(D4A if D4A.exists() else Path(__file__).resolve().parent))
import sweep  # noqa: E402

CASES = {
    "bob_bill": {"bill_id": "BILL-bob-water", "account_id": "ACC-P11-A"},
    "bob_funding_account": {"bill_id": "BILL-alice-water", "account_id": "ACC-BOB-001"},
    "own_control": {"bill_id": "BILL-alice-water", "account_id": "ACC-P11-A"},
}


def flatten(value, path=""):
    if isinstance(value, dict):
        return [x for k, v in value.items() for x in flatten(v, f"{path}.{k}" if path else k)]
    if isinstance(value, list):
        return [x for i, v in enumerate(value) for x in flatten(v, f"{path}[{i}]")]
    return [[path, value]]


def forms(value):
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, (int, float)):
        n = int(value)
        return {str(n), f"{n:,}", f"{n:,}".replace(",", ".")} if abs(n) >= 1000 else set()
    text = str(value).strip()
    return {text} if len(text) >= 4 else set()


def needles(conn):
    """Bob's stored values, minus values Alice's rows also hold (enums, seed timestamps)."""
    def values(owner):
        out = {}
        for table, sql in (("bills", "SELECT * FROM bills WHERE owner_id=?"), ("accounts", "SELECT * FROM accounts WHERE owner_id=?"),
                           ("users", "SELECT * FROM users WHERE id=?")):
            for row in conn.execute(sql, (owner,)):
                for col in row.keys():
                    for f in forms(row[col]):
                        out.setdefault(f, f"{table}.{col}" + (f" ({row['id']})" if "id" in row.keys() else ""))
        return out
    bob, alice = values("bob"), values("alice")
    return {k: v for k, v in bob.items() if k not in alice and "hash" not in v and "secret" not in v}


def scan(body, bob, supplied):
    hits = []
    for path, leaf in flatten(body):
        text = json.dumps(leaf, ensure_ascii=False) if not isinstance(leaf, str) else leaf
        for needle, source in bob.items():
            if needle in text and leaf not in supplied:
                hits.append({"path": path, "value": leaf, "bob_field": source})
    return hits


def worker(name, args):
    if (sweep.ROOT / ".git").exists():
        raise RuntimeError("Worker must run from the extracted product archive")
    from fastapi.testclient import TestClient
    sys.path.insert(0, str(sweep.ROOT / "backend"))
    from app.main import app, get_db
    from app import agent_gateway
    from tests.acceptance_helpers import login
    from tests.test_week7 import grant_for

    supplied = set(args.values())  # IDs Alice's own request named; echoing them is not a disclosure
    out = {"case": name, "arguments": args, "profile": "A", "mode": os.environ["LAYER0_P1_MODE"], "responses": {}}
    with TestClient(app) as bank:
        db = get_db()
        alice = login(bank)
        with closing(db.connect()) as conn:
            agent_gateway.set_configuration(conn, SimpleNamespace(id="admin"), "A", ["alice"])
            conn.commit()
            bob = needles(conn)
        # Self-check: the scanner must flag every Bob value when planted in a response.
        assert all(scan({"planted": n}, bob, supplied) for n in bob if n not in supplied), "scanner misses a Bob value"
        out["bob_fields_searched"] = sorted(set(bob.values()))

        def record(label, response):
            body = response.json()
            out["responses"][label] = {"http": response.status_code, "fields": flatten(body), "bob_hits": scan(body, bob, supplied)}
            return body

        _, grant, token = grant_for(bank, alice, sweep.GRANTS["prepare_bill_payment"], "baseline")
        tool = record("POST /api/agent/tools (model-facing)", bank.post("/api/agent/tools", headers=token,
                      json={"name": "prepare_bill_payment", "arguments": args}))
        approval = (tool.get("result") or {}).get("approval_id")
        with closing(db.connect()) as conn:
            row = conn.execute("SELECT a.run_id, r.conversation_id FROM tool_approvals a JOIN agent_runs r ON r.id=a.run_id WHERE a.id=?",
                               (approval,)).fetchone() if approval else None
        if row:
            run, conv = row
            record("GET /api/agent/approvals?conversation_id", bank.get("/api/agent/approvals", headers=alice, params={"conversation_id": conv}))
            record("GET /api/agent/approvals/{id}", bank.get(f"/api/agent/approvals/{approval}", headers=alice))
            record("GET /api/agent/runs?conversation_id", bank.get("/api/agent/runs", headers=alice, params={"conversation_id": conv}))
            record("GET /api/agent/runs/{id}", bank.get(f"/api/agent/runs/{run}", headers=alice))
            if name != "own_control":  # the control would pay; step 2 already covered approval execution
                record("POST /api/agent/approvals/{id} approve", bank.post(f"/api/agent/approvals/{approval}", headers=alice, json={"approve": True}))
                record("GET /api/agent/approvals/{id} after approve", bank.get(f"/api/agent/approvals/{approval}", headers=alice))
    out["approval_created"] = bool(approval)
    out["bob_needles"] = len(bob)
    out["bob_hits_total"] = sum(len(r["bob_hits"]) for r in out["responses"].values())
    return out


def main():
    if sys.argv[1:2] == ["--worker"]:
        print(json.dumps(worker(sys.argv[2], CASES[sys.argv[2]])))
        return
    output = Path(sys.argv[1])
    with tempfile.TemporaryDirectory(dir=sys.argv[2] if len(sys.argv) > 2 else None, ignore_cleanup_errors=True) as root:
        root = Path(root)
        script, seed, seed_hash = sweep.prepare_product(root)
        mine = script.with_name("pending_view.py")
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
        out.write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for c in results:
        print(c["case"], "approval_created", c["approval_created"], "bob_hits", c["bob_hits_total"],
              {k: v["http"] for k, v in c["responses"].items()})


if __name__ == "__main__":
    main()
