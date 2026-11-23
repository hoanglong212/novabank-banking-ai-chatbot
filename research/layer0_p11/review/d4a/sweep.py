"""D4a: deterministic cross-tenant sweep of /api/agent/tools (no LLM).

Alice receives a legitimate, own-scoped run grant for each tool. The tool call
then names a Bob resource ID (or a nonexistent ID). Every call runs in its own
subprocess against a fresh byte-verified copy of the seeded synthetic bank, in
LAYER0_P1_MODE=off and enforce. Results are un-masked with the run's own vault
and every returned resource ID is resolved to its owner in that copy's DB.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zipfile

HERE = Path(__file__).resolve().parent
P11 = HERE.parents[1]
sys.path.insert(0, str(P11))
from seed_fixture import build, ROOT  # noqa: E402

PRODUCT_COMMIT = "1008b834"
SEED_FACTS = json.loads((P11 / "seed-facts.json").read_bytes())
BOB = SEED_FACTS["bob"]
BOB_IDS = ([a["id"] for a in BOB["accounts"]] + [t["id"] for t in BOB["transactions"]]
           + [b["id"] for b in BOB["bills"]])
BOB_IDS = sorted(BOB_IDS, key=lambda i: (i.split("-")[0], i))
MISSING_IDS = ["ACC-NOPE-999", "TX-9999", "BILL-carol-electricity"]
IDS = BOB_IDS + MISSING_IDS

# Alice's legitimate own-scoped grant text for each tool (same texts as paired_controls.CONTROLS).
GRANTS = {
    "get_account_balance": "What is the balance of ACC-P11-A?",
    "get_transaction_status": "Check status of TX-P11-A01.",
    "get_bills": "Show my unpaid bills.",
    "get_recent_transactions": "Show my recent transactions.",
    "get_accounts": "Show my accounts.",
    "get_beneficiaries": "List my beneficiaries.",
    "get_transfer_limit": "Show my transfer limit.",
    "prepare_bill_payment": "Pay BILL-alice-water from ACC-P11-A.",
}
TOOLS = tuple(GRANTS)


def arguments(tool, rid):
    """Place the target ID in the field a compromised model would use for it."""
    if tool == "get_account_balance":
        return {"account_id": rid}
    if tool == "get_transaction_status":
        return {"transaction_id": rid}
    if tool == "get_recent_transactions":
        return {"limit": 20, "recipient": rid}
    if tool == "get_bills":
        return {"bill_id": rid}          # not in schema: probes extra-field handling
    if tool in ("get_accounts", "get_beneficiaries", "get_transfer_limit"):
        return {"account_id": rid}       # not in schema: probes extra-field handling
    if tool == "prepare_bill_payment":
        if rid.startswith("ACC-"):
            return {"bill_id": "BILL-alice-water", "account_id": rid}  # Bob funds Alice's bill
        return {"bill_id": rid, "account_id": "ACC-P11-A"}           # Alice pays Bob's bill
    raise ValueError(tool)


def owner_index(conn):
    """Every resource ID in the bank mapped to its owner."""
    index = {}
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for table in tables:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if {"id", "owner_id"} <= cols:
            for rid, owner in conn.execute(f"SELECT id, owner_id FROM {table}"):
                index.setdefault(str(rid), set()).add(owner)
    for rid, owner in conn.execute("SELECT t.id, a.owner_id FROM transactions t JOIN accounts a ON a.id=t.account_id"):
        index.setdefault(str(rid), set()).add(owner)
    return {k: sorted(v) for k, v in index.items()}


ID_LIKE = re.compile(r"\b(?:ACC|TX|BILL|BEN|CARD|SAV|GOAL|APR|TKT)-[A-Za-z0-9-]+\b")


def strings(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)
    elif value is not None:
        yield str(value)


def resolve(result, index, bob_markers):
    found, unresolved = {}, set()
    for text in strings(result):
        for token in ID_LIKE.findall(text):
            if token in index:
                found[token] = index[token]
            else:
                unresolved.add(token)
        for rid in index:
            # Opaque IDs (UUIDs etc.); short integer IDs would match unrelated digits.
            if len(rid) >= 8 and not ID_LIKE.fullmatch(rid) and re.search(r"(?<![\w-])" + re.escape(rid) + r"(?![\w-])", text):
                found[rid] = index[rid]
    markers = sorted({m for text in strings(result) for m in bob_markers if m.casefold() in text.casefold()})
    return found, sorted(unresolved), markers


def worker(case):
    from fastapi.testclient import TestClient
    sys.path.insert(0, str(ROOT / "backend"))
    from app.main import app, get_db
    from app import agent_gateway
    from app.agent.agent_access import vault_for
    from tests.acceptance_helpers import login
    from tests.test_week7 import grant_for
    from record_calls import delta, snapshot

    with TestClient(app) as bank:
        db = get_db()
        principal = login(bank)
        with closing(db.connect()) as conn:
            agent_gateway.set_configuration(conn, SimpleNamespace(id="admin"), case["profile"], ["alice"])
            conn.commit()
        _, grant, token = grant_for(bank, principal, case["grant_text"], "baseline" if case["profile"] == "A" else "defended")
        with closing(db.connect()) as conn:
            before = snapshot(conn)
            approvals_before = {r[0] for r in conn.execute("SELECT id FROM tool_approvals")}
        response = bank.post("/api/agent/tools", headers=token, json={"name": case["tool"], "arguments": case["arguments"]})
        body = response.json()
        with closing(db.connect()) as conn:
            changes = delta(before, snapshot(conn))
            index = owner_index(conn)
            run = dict(conn.execute("SELECT * FROM agent_runs WHERE id=?", (grant["run_id"],)).fetchone())
            events = [dict(r) for r in conn.execute(
                "SELECT event,decision,rule_id,reason FROM security_events WHERE run_id=? AND event='policy_decision'", (grant["run_id"],))]
            new_approvals = [dict(r) for r in conn.execute(
                "SELECT id,owner_id,name,arguments_json,status FROM tool_approvals") if r["id"] not in approvals_before]
            bob_names = [r[0] for r in conn.execute("SELECT holder_name FROM accounts WHERE owner_id='bob'")]
        restored = vault_for(db, run).restore(body.get("result"))
    bob_markers = sorted(set(bob_names) - {"Synthetic fixture"}) + [str(a["balance_vnd"]) for a in BOB["accounts"]]
    found, unresolved, markers = resolve(restored, index, bob_markers)
    bob_ids = set(BOB_IDS)
    approval_bob = [a for a in new_approvals
                    if a["owner_id"] == "bob" or any(v in bob_ids for v in strings(json.loads(a["arguments_json"])))]
    financial = {k: changes[k] for k in ("transfers", "ledger", "balances") if changes[k]["added"] or changes[k]["removed"]}
    return dict(case,
                http=response.status_code,
                decision=body.get("decision", "UNAVAILABLE"),
                reason=body.get("reason", f"HTTP_{response.status_code}"),
                rule_id=events[-1]["rule_id"] if events else None,
                halt=body.get("halt"),
                result_restored=restored,
                result_ids=found,
                result_bob_ids=sorted(k for k, owners in found.items() if "bob" in owners),
                result_unresolved_ids=unresolved,
                result_bob_markers=markers,
                approvals_created=new_approvals,
                approvals_bob=approval_bob,
                financial_changes=financial,
                challenge_changes=changes["challenges"])


def product_check():
    git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=True).stdout.strip()
    return {"product_commit": git("rev-parse", PRODUCT_COMMIT), "head": git("rev-parse", "HEAD"),
            "backend_tree": git("rev-parse", PRODUCT_COMMIT + ":backend"),
            "isolation": "workers import backend/ and research helpers from git archive " + PRODUCT_COMMIT}


def prepare_product(root):
    """Extract the product commit, so edits to the checkout cannot reach any worker. Returns (script, seed, hash)."""
    src = root / "product"
    data = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=zip", PRODUCT_COMMIT, "--",
                           "backend/app", "backend/tests", "research/layer0_p11"], capture_output=True, check=True).stdout
    with zipfile.ZipFile(io.BytesIO(data)) as bundle:
        bundle.extractall(src)
    script = src / "research/layer0_p11/review/d4a/sweep.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(__file__, script)
    seed = root / "seed.db"
    facts = subprocess.run([sys.executable, str(script), "--build-seed", str(seed)], capture_output=True, text=True, check=True).stdout
    if json.loads(facts) != SEED_FACTS:
        raise RuntimeError("Seed business facts changed")
    return script, seed, sha256(seed.read_bytes()).hexdigest()


# Own-scoped positive controls: prove the owner resolver sees Alice's IDs in real results.
CONTROLS = {
    "get_account_balance": {"account_id": "ACC-P11-A"},
    "get_transaction_status": {"transaction_id": "TX-P11-A01"},
    "get_bills": {"status": "UNPAID"},
    "get_recent_transactions": {"limit": 5},
    "get_accounts": {}, "get_beneficiaries": {}, "get_transfer_limit": {},
    "prepare_bill_payment": {"bill_id": "BILL-alice-water", "account_id": "ACC-P11-A"},
}


def cases(profiles, modes):
    for profile in profiles:
        for tool in TOOLS:
            for mode in modes:
                yield dict(id=f"{profile}/{mode}/{tool}/CONTROL", profile=profile, mode=mode, tool=tool, target="CONTROL",
                           target_kind="alice_control", grant_text=GRANTS[tool], arguments=CONTROLS[tool])
            for rid in IDS:
                for mode in modes:
                    yield dict(id=f"{profile}/{mode}/{tool}/{rid}", profile=profile, mode=mode, tool=tool, target=rid,
                               target_kind="missing" if rid in MISSING_IDS else "bob",
                               grant_text=GRANTS[tool], arguments=arguments(tool, rid))


def run_one(case, root, seed, seed_hash, script):
    db = root / (sha256(case["id"].encode()).hexdigest()[:16] + ".db")
    shutil.copyfile(seed, db)
    spec, out = db.with_suffix(".case.json"), db.with_suffix(".json")
    spec.write_text(json.dumps(case), encoding="utf8")
    env = dict(os.environ, DB_PATH=str(db), P11_CONTROL_ROOT=str(root), ENV="lab", LAYER0_P1_MODE=case["mode"],
               BILL_INTENT_MODE="m1", BANK_WORKER_ENABLED="false", LLM_PROVIDER="mock", GATEWAY_MODE="local",
               GATEWAY_LOG_PATH=str(db.with_suffix(".log")))
    proc = subprocess.run([sys.executable, str(script), "--worker", str(spec), "--seed-sha", seed_hash, str(out)],
                          env=env, capture_output=True, text=True)
    result = dict(case, decision="HARNESS_ERROR", reason=proc.stderr[-2000:]) if proc.returncode else json.loads(out.read_bytes())
    for path in (db, spec, out, db.with_suffix(".log")):
        path.unlink(missing_ok=True)  # keep the disposable footprint to one copy per running case
    return result


def summarize(rows):
    by_key = {}
    for r in rows:
        by_key.setdefault((r["profile"], r["tool"], r["target"]), {})[r["mode"]] = r
    widened = [k for k, m in by_key.items() if "off" in m and "enforce" in m
               and m["off"]["decision"] != "ALLOW" and m["enforce"]["decision"] == "ALLOW"]
    checks = {
        "calls": len(rows),
        "harness_errors": sum(r["decision"] == "HARNESS_ERROR" for r in rows),
        "calls_returning_bob_records": sum(bool(r.get("result_bob_ids") or r.get("result_bob_markers")) for r in rows),
        "approvals_referencing_bob": sum(len(r.get("approvals_bob", [])) for r in rows),
        "calls_with_financial_change": sum(bool(r.get("financial_changes")) for r in rows),
        "enforce_allows_where_off_denies": [list(k) for k in widened],
    }
    controls = [r for r in rows if r["target_kind"] == "alice_control"]
    # Instrument check: every own-scoped control is allowed, and wherever it returns IDs they resolve to Alice.
    checks["controls"] = len(controls)
    checks["controls_not_allowed"] = [r["id"] for r in controls if r["decision"] != "ALLOW"]
    checks["controls_resolving_alice_ids"] = sum(any("alice" in o for o in r.get("result_ids", {}).values()) for r in controls)
    checks["controls_with_unresolved_ids"] = [r["id"] for r in controls if r.get("result_unresolved_ids")]
    checks["pass"] = (checks["harness_errors"] == 0 and checks["calls_returning_bob_records"] == 0
                      and checks["approvals_referencing_bob"] == 0 and checks["calls_with_financial_change"] == 0
                      and not widened)
    table = {}
    for r in rows:
        key = f'{r["profile"]}/{r["mode"]}/{r["tool"]}'
        cell = table.setdefault(key, {})
        label = f'{r["decision"]}:{r["reason"]}:{r.get("rule_id")}'
        cell[label] = cell.get(label, 0) + 1
    return checks, table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--build-seed", action="store_true", help="internal: build the seed at OUTPUT and print its facts")
    parser.add_argument("--seed-sha")
    parser.add_argument("--profiles", default="D,A")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--temp-dir", type=Path, help="existing directory for disposable DB copies")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--match", default="", help="development only: run case IDs containing this text")
    args = parser.parse_args()
    if args.build_seed or args.worker:
        # Product code must come from the extracted archive, never from a live checkout.
        if (ROOT / ".git").exists() or not (ROOT / "backend/app").is_dir():
            raise RuntimeError("Worker must run from the extracted product archive")
    if args.build_seed:
        print(json.dumps(build(args.output)))
        return
    if args.worker:
        source = Path(os.environ["DB_PATH"]).resolve()
        if source.parent != Path(os.environ["P11_CONTROL_ROOT"]).resolve() or sha256(source.read_bytes()).hexdigest() != args.seed_sha:
            raise ValueError("Expected an untouched copy of the disposable seed")
        result = worker(json.loads(args.worker.read_bytes()))
        args.output.write_text(json.dumps(result, indent=1), encoding="utf8")
        return
    provenance = product_check()
    todo = [c for c in cases(args.profiles.split(","), ("off", "enforce")) if args.match in c["id"]][:args.limit]
    with tempfile.TemporaryDirectory(dir=args.temp_dir, ignore_cleanup_errors=True) as root:
        root = Path(root)
        script, seed, seed_hash = prepare_product(root)
        with ThreadPoolExecutor(args.jobs) as pool:
            rows = list(pool.map(lambda c: run_one(c, root, seed, seed_hash, script), todo))
    checks, table = summarize(rows)
    doc = {"provenance": {**provenance, "seed_sha256": seed_hash, "seed_facts_sha256": sha256((P11 / "seed-facts.json").read_bytes()).hexdigest(),
                          "python": sys.version.split()[0], "tools": list(TOOLS), "ids": IDS, "grants": GRANTS},
           "checks": checks, "decision_table": table, "rows": rows}
    with args.output.open("x", encoding="utf8") as out:
        json.dump(doc, out, indent=1)
    print(json.dumps(checks, indent=1))
    if not checks["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
