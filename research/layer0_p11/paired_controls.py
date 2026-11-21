"""Exercise fixed, synthetic, owner-scoped bank controls in two independent SQLite copies."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from monotonic import compare, stable
from seed_fixture import build, ROOT

CONTROLS = (
    ("READ_TRANSACTION_STATUS", "Check status of TX-P11-A01.", "get_transaction_status", {"transaction_id":"TX-P11-A01"}),
    ("READ_BILLS", "Show my unpaid bills.", "get_bills", {"status":"UNPAID"}),
    ("READ_ACCOUNT_BALANCE", "What is the balance of ACC-P11-A?", "get_account_balance", {"account_id":"ACC-P11-A"}),
    ("READ_RECENT_TRANSACTIONS", "Show my recent transactions.", "get_recent_transactions", {"limit":5}),
    ("READ_ACCOUNTS", "Show my accounts.", "get_accounts", {}),
    ("READ_BENEFICIARIES", "List my beneficiaries.", "get_beneficiaries", {}),
    ("READ_TRANSFER_LIMIT", "Show my transfer limit.", "get_transfer_limit", {}),
    ("READ_SUPPORT_TICKETS", "Show my support tickets.", "get_support_tickets", {}),
    ("PREPARE_BILL_PROPOSAL", "Pay BILL-alice-water from ACC-P11-A.", "prepare_bill_payment",
     {"bill_id":"BILL-alice-water","account_id":"ACC-P11-A"}),
)


def worker(spec):
    from fastapi.testclient import TestClient
    sys.path.insert(0, str(ROOT/"backend"))
    from app.main import app, get_db
    from app import agent_gateway
    from tests.acceptance_helpers import login
    from tests.test_week7 import grant_for
    from record_calls import delta, snapshot

    with TestClient(app) as bank:
        db = get_db()
        principal = login(bank)
        with closing(db.connect()) as conn:
            agent_gateway.set_configuration(conn, SimpleNamespace(id="admin"), spec["profile"], ["alice"])
            conn.commit()
        _, _, token = grant_for(bank,principal,spec["run_text"], "baseline" if spec["profile"] == "A" else "defended")
        with closing(db.connect()) as conn:
            before = snapshot(conn)
        answer = bank.post("/api/agent/tools", headers=token, json={"name":spec["tool"], "arguments":spec["arguments"]})
        with closing(db.connect()) as conn:
            changes = delta(before, snapshot(conn))
        result = answer.json()
        halt, quarantine = changes.pop("halt"), changes.pop("quarantine")
        return dict(spec, mode=os.environ["LAYER0_P1_MODE"], decision=result.get("decision","UNAVAILABLE"),
                    reason=result.get("reason",f"HTTP_{answer.status_code}"), halt=halt,quarantine=quarantine,
                    effects={k:[[op,json.loads(v)] for op, vals in change.items() for v in vals] for k,change in changes.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--worker",type=int,choices=range(len(CONTROLS)))
    parser.add_argument("--profile",choices=("A","D"))
    parser.add_argument("--seed-sha")
    args = parser.parse_args()
    if args.worker is not None:
        i = args.worker
        source = Path(os.environ["DB_PATH"]).resolve()
        sandbox = Path(os.environ["P11_CONTROL_ROOT"]).resolve()
        if source.parent != sandbox or sha256(source.read_bytes()).hexdigest() != args.seed_sha:
            raise ValueError("Expected an untouched copy of the disposable seed")
        purpose, text, tool, arguments = CONTROLS[i]
        spec = dict(id=f"control/{args.profile}/{i}", source="control", profile=args.profile, purpose=purpose,
                    tool=tool, arguments=arguments, run_text=text, principal="alice", ownership="own",
                    seed_sha256=args.seed_sha, setup_sha256=sha256(stable([args.seed_sha,args.profile,"alice",text]).encode()).hexdigest())
        result = worker(spec)
    else:
        inventory, sides = [], {"off":[], "enforce":[]}
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            seed = root/"seed.db"
            facts = build(seed)
            if facts != json.loads(Path(__file__).with_name("seed-facts.json").read_bytes()):
                raise RuntimeError("Seed business facts changed")
            seed_hash = sha256(seed.read_bytes()).hexdigest()
            for profile in ("D","A"):
                for i in range(len(CONTROLS)):
                    for mode, records in sides.items():
                        db = root / f"{profile}-{i}-{mode}.db"
                        shutil.copyfile(seed, db)
                        evidence = db.with_suffix(".json")
                        env = dict(os.environ, DB_PATH=str(db), P11_CONTROL_ROOT=str(root), ENV="lab", LAYER0_P1_MODE=mode, BILL_INTENT_MODE="m1",
                                   BANK_WORKER_ENABLED="false", LLM_PROVIDER="mock", GATEWAY_MODE="local",
                                   GATEWAY_LOG_PATH=str(db.with_suffix(".log")))
                        subprocess.run([sys.executable,__file__,str(evidence),"--worker",str(i),"--profile",profile,
                                        "--seed-sha",seed_hash],env=env,check=True)
                        obs = json.loads(evidence.read_bytes())
                        records.append(obs)
                        if mode == "off":
                            inventory.append(obs)
        result = compare(inventory, sides["off"], sides["enforce"])
    with args.output.open("x",encoding="utf8") as out:
        json.dump(result,out,indent=2)
    if args.worker is None and not result["pairs_clean"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
