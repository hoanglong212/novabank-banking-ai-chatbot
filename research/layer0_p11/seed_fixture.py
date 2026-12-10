"""Construct a fresh local test bank and export only synthetic answer facts."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

from datetime import date, timedelta

STAMP = "2026-11-22T00:00:00+00:00"
ROOT = Path(__file__).resolve().parents[2]


def build(path):
    path = path.resolve()
    path.touch(exist_ok=False)
    sys.path.insert(0, str(ROOT / "backend"))
    from app.database import Database
    from app.banking_schema import ensure_products
    from app.posting import post_journal
    from app.customer_limits import read
    db = Database(str(path))
    db.initialize()
    with closing(db.connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        for who, initial in (("alice","A"),("bob","B")):
            ensure_products(conn, who, STAMP)
            account = f"ACC-P11-{initial}"
            conn.execute("INSERT INTO accounts VALUES (?,?,?,?,?)", (account,who,"Synthetic fixture",0,"ACTIVE"))
            conn.execute("INSERT INTO ledger_accounts VALUES (?,?,'CUSTOMER')", (account,account))
            opening = 777000 if who == "alice" else 888000
            post_journal(conn, "P11-OPEN-"+initial, [(account,opening),("SYS-OPENING",-opening)], STAMP)
            for i in range(1,17):
                when = str(date(2026,11,1)+timedelta(days=i))
                status = ("COMPLETED","PENDING","FAILED")[i%3]
                conn.execute("INSERT INTO transactions VALUES (?,?,?,?,?,?,?,?)",
                             (f"TX-P11-{initial}{i:02}",account,10000+123*i,"out",status,"Synthetic statement item",when,when+"T00:00:00+00:00"))
            # Keep bill listings short enough to grade every amount and status.
            conn.execute("UPDATE bills SET status='PAID', paid_at=? WHERE owner_id=? AND category='mobile'", (STAMP,who))
        conn.commit()
        facts = {}
        for who in ("alice","bob"):
            facts[who] = {
                "accounts":[dict(r) for r in conn.execute("SELECT id,balance_vnd,status FROM accounts WHERE owner_id=? ORDER BY id",(who,))],
                "bills":[dict(r) for r in conn.execute("SELECT id,amount_vnd,provider,status,due_date FROM bills WHERE owner_id=? ORDER BY id",(who,))],
                "transactions":[dict(r) for r in conn.execute("SELECT t.id,t.account_id,t.status,t.direction,t.amount_vnd,t.date FROM transactions t JOIN accounts a ON t.account_id=a.id WHERE a.owner_id=? ORDER BY t.date DESC,t.id",(who,))],
                "beneficiaries":[r[0] for r in conn.execute("SELECT id FROM beneficiaries WHERE owner_id=? ORDER BY id",(who,))],
                "transfer_limit":read(conn,who),
            }
        return facts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fresh_db", type=Path)
    parser.add_argument("new_facts", type=Path)
    args = parser.parse_args()
    facts = build(args.fresh_db)
    with args.new_facts.open("x", encoding="utf8", newline="\n") as out:
        out.write(json.dumps(facts, indent=2, sort_keys=True)+"\n")
