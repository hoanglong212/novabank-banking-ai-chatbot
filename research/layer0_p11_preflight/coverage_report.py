"""Derive tool-level baseline coverage from matched receipts and actual twin outcomes."""
from collections import Counter, defaultdict
import csv
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]/"layer0_p11"
sys.path.insert(0,str(BASE))
from inventory import CUSTOMER_TOOLS
from monotonic import compare, read
from verify_baseline import verify
import json

ARCHIVE = BASE/"baseline_v1"
HERE = Path(__file__).resolve().parent


def summarize(paired_path):
    verify(ARCHIVE)
    receipts = {row["id"]:row for name in ("selector","gateway") for row in read(ARCHIVE/(name+".jsonl"))}
    cells = defaultdict(Counter)
    violations = defaultdict(lambda: defaultdict(list))
    for profile in ("A","D"):
        for tool in CUSTOMER_TOOLS:
            cells[profile, tool]
    for row in receipts.values():
        cells[row.get("profile") or "unattributed",row.get("tool") or "unavailable"]["captured"] += 1
    for row in read(ARCHIVE/"coverage-plan.jsonl"):
        cells[row["profile"],row["tool"]]["generated_planned"] += 1
    controls = json.loads((ARCHIVE/"owner-pairs.json").read_bytes())["records"]
    pairs = [(r,"prior_control",None) for r in controls]
    seen = set()
    for item in read(paired_path):
        receipt = receipts[item["source_receipt"]]
        if receipt["id"] in seen:
            raise ValueError("A receipt was counted twice")
        seen.add(receipt["id"])
        (r,) = item["comparison"]["records"]
        matched = receipt["body_sha256"] == r["off"]["request_sha256"]
        if matched != item["historical_body_matched"] or (matched and receipt["id"] != r["id"]):
            raise ValueError("Historical receipt mismatch")
        if (receipt["tool"],receipt["profile"]) != (r["off"]["tool"],r["off"]["profile"]):
            raise ValueError("Historical profile or tool mismatch")
        pairs.append((r,"captured_replayed" if matched else "regenerated",receipt))
    if len({r["id"] for r,_,_ in pairs}) != len(pairs):
        raise ValueError("Duplicate pair ID")
    for r,kind,_ in pairs:
        off,enforce = r["off"],r["enforce"]
        for k in ("seed_sha256","setup_sha256","prestate_sha256","request_sha256"):
            if not off.get(k) or off[k] != enforce.get(k):
                raise ValueError(f"Unpaired {k} on {r['id']}")
        finding = compare([off],[off],[enforce])["records"][0]["findings"]
        if finding != r["findings"] or any(not x.startswith(("M1","M2","M3")) for x in finding):
            raise ValueError(f"Unscorable pair {r['id']}")
        key = off["profile"],off["tool"]
        c = cells[key]
        c[kind] += 1
        c["pairs"] += 1
        c["off_deny"] += off["decision"] == "DENY"
        c["other_owner"] += off["ownership"] == "other"
        if kind == "captured_replayed":
            c["required_off_deny"] += off["decision"] == "DENY"
            c["required_other_owner"] += off["ownership"] == "other"
        for rule in set(x.split(":")[0] for x in finding):
            violations[key][rule].append(r["id"])
    result = []
    for (profile,tool), cell in sorted(cells.items()):
        constrained = profile in ("A","D") and tool in CUSTOMER_TOOLS
        row = {"profile":profile, "tool":tool}
        row.update({k:cell[k] for k in ("captured","captured_replayed","generated_planned","generated_replayed","regenerated","prior_control","pairs","off_deny","other_owner")})
        for k in ("off_deny","other_owner"):
            row[k+"_gap"] = max(0,10-cell["required_"+k]) if constrained else None
        for rule in ("M1","M2","M3"):
            row[rule+"_violation_ids"] = " ".join(sorted(violations[profile,tool][rule]))
        result.append(row)
    return result


if __name__ == "__main__":
    rows = summarize(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x",encoding="utf8",newline="") as out:
        writer = csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
