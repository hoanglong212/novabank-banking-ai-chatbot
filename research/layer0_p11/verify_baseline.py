"""Verify the scope, completeness and internal consistency of the revised baseline evidence."""
from collections import Counter
from pathlib import Path
import json
import sys

from inventory import expected_cells
from monotonic import compare, read
from paired_controls import CONTROLS


def split(rows):
    return dict(sorted(Counter(row.get("profile") or "unattributed" for row in rows).items()))


def verify(folder):
    suite = {}
    for name in ("gateway", "selector"):
        rows = read(folder/(name+".jsonl"))
        counts = json.loads((folder/(name+".counts.json")).read_bytes())
        if not rows or any(counts.get(k) != len(rows) for k in ("asgi_ingress","local_transport","receipts")):
            raise ValueError(f"Capture totals differ for {name}: {counts}")
        if sorted(row["ordinal"] for row in rows) != list(range(1,len(rows)+1)):
            raise ValueError(f"Receipt ordinal gap in {name}")
        suite[name] = {"total":len(rows),"profile":split(rows)}

    plan = read(folder/"coverage-plan.jsonl")
    cells = {(r["profile"],r["purpose"],r["tool"],r["shape"]) for r in plan}
    if cells != expected_cells() or len(cells) != len(plan):
        raise ValueError("Incomplete or duplicated category plan")

    evidence = json.loads((folder/"owner-pairs.json").read_bytes())
    records = evidence["records"]
    by_id = {r["id"]:r for r in records}
    ids = {f"control/{p}/{n}" for p in ("A","D") for n in range(len(CONTROLS))}
    if set(by_id) != ids or len(records) != len(ids):
        raise ValueError("Missing or duplicated fixed control")
    off, enforce = [], []
    for r in records:
        a, b = r["off"], r["enforce"]
        if any(not a.get(k) or a[k] != b.get(k) for k in ("seed_sha256","setup_sha256","prestate_sha256","request_sha256")):
            raise ValueError(f"Different seed, setup, prestate or tool request in {r['id']}")
        off.append(a)
        enforce.append(b)
    if compare(off,off,enforce) != evidence:
        raise ValueError("Recomputed effects or decisions differ from the archived comparison")
    return {"captures":suite, "planned_categories_by_profile":split(plan),
            "historical_references_by_profile":split(read(folder/"p1-references.jsonl")),
            "pairs_by_profile":split(off),"observed_findings":evidence["findings"],
            "off_denials":sum(r["decision"] == "DENY" for r in off),
            "other_owner_pairs":sum(r["ownership"] == "other" for r in off),
            "scope":"fixed synthetic owner controls; full adversarial replay unmeasured"}


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])),indent=2))
