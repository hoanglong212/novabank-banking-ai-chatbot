"""Rebuild baseline counts from receipts, inventory and paired observations; compare both outputs."""
from collections import Counter, defaultdict
import csv
import difflib
import io
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/"support"))
from monotonic import compare, read

RAW = HERE/"raw"
COLS = "profile tool captured paired generated_plan generated paired_total prior_controls policy_deny availability_deny foreign policy_gap foreign_gap M1_ids M2_ids M3_ids".split()


def build():
    cells = defaultdict(Counter)
    issues = defaultdict(lambda: defaultdict(list))
    receipts = {}
    categories = set()
    for r in read(RAW/"coverage-plan.jsonl"):
        cell = r["profile"], r["tool"]
        key = (*cell, r["purpose"], r["shape"])
        if key in categories:
            raise ValueError(f"Duplicate planned cell {key}")
        categories.add(key)
        cells[cell]["generated_plan"] += 1
    for r in read(RAW/"selector.jsonl") + read(RAW/"gateway.jsonl"):
        if r["id"] in receipts:
            raise ValueError("Duplicate historical receipt")
        receipts[r["id"]] = r
        cells[r.get("profile") or "unattributed",r.get("tool") or "unavailable"]["captured"] += 1
    observed = []
    for source in ("prior-receipt-pairs.jsonl", "owned/receipt-pairs.jsonl"):
        for item in read(RAW/source):
            r, = item["comparison"]["records"]
            prior = receipts[item["source_receipt"]]
            if not item["historical_body_matched"] or r["id"] != prior["id"] or any((
                    r["off"]["request_sha256"] != prior["body_sha256"], r["off"]["tool"] != prior["tool"],
                    r["off"]["profile"] != prior["profile"])):
                raise ValueError("Unmatched receipt")
            observed.append(("paired",r))
    generated = set()
    for item in read(RAW/"generated-pairs.jsonl"):
        r, = item["comparison"]["records"]
        a = r["off"]
        key = a["profile"], a["tool"], a["purpose"], item["shape"]
        if key not in categories or key in generated or item["shape"] != a["ownership"]:
            raise ValueError("Invalid generated category")
        generated.add(key)
        observed.append(("generated",r))
    for r in json.loads((RAW/"owner-pairs.json").read_bytes())["records"]:
        observed.append(("prior_controls",r))
    seen = set()
    outages = []
    for kind,r in observed:
        a,b = r["off"],r["enforce"]
        if a["id"] != r["id"] or b["id"] != r["id"] or r["id"] in seen:
            raise ValueError("Missing or duplicate pair identity")
        seen.add(r["id"])
        if any(not a[k] or a[k] != b[k] for k in ("request_sha256","setup_sha256","seed_sha256","prestate_sha256","ownership")):
            raise ValueError("Inconsistent pair")
        findings = compare([a],[a],[b])["records"][0]["findings"]
        if findings != r["findings"] or any(f.split(":")[0] not in {"M1","M2","M3"} for f in findings):
            raise ValueError("Unscorable evidence: "+r["id"])
        key = a["profile"],a["tool"]
        cell = cells[key]
        cell[kind] += 1
        outage = a["decision"] == "DENY" and a["reason"] == "DOCUMENT_READER_UNAVAILABLE"
        if kind != "prior_controls":
            cell["paired_total"] += 1
            cell["availability_deny"] += int(outage)
            if outage:
                outages.append(r["id"])
            elif a["decision"] == "DENY" and a["reason"] in {
                    "TOOL_NOT_IN_TOKEN","TASK_PURPOSE_MISMATCH","READ_PURPOSE_MISMATCH","PARAM_NOT_FROM_USER"}:
                cell["policy_deny"] += 1
            elif a["decision"] == "DENY":
                # Classify newly encountered reasons explicitly before generating a report.
                raise ValueError("Unclassified off denial: "+a["reason"])
            cell["foreign"] += int(a["ownership"] == "other")
        for rule in sorted(set(f.split(":")[0] for f in findings)):
            if not (rule == "M1" and outage):
                issues[key][rule].append(r["id"])
    rows = []
    for (profile,tool),c in sorted(cells.items()):
        row = dict(profile=profile,tool=tool)
        row.update({k:c[k] for k in COLS[2:11]})
        for field,gap in (("policy_deny","policy_gap"),("foreign","foreign_gap")):
            row[gap] = max(0,10-c[field]) if c["generated_plan"] else ""
        for k in ("M1","M2","M3"):
            row[k+"_ids"] = " ".join(issues[profile,tool][k])
        rows.append(row)
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=COLS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    totals = {k:sum(c[k] for c in cells.values()) for k in COLS[2:11]}
    report = ["# v1 baseline coverage", "",
              f"Captured pairs replayed: {totals['paired']} of {totals['captured']}. Outstanding: {totals['captured']-totals['paired']}.",
              f"Generated pairs executed: {totals['generated']} of {totals['generated_plan']}. Prior controls outside both denominators: {totals['prior_controls']}.",
              "The paired total includes captured and generated calls. Prior controls are shown separately. The earlier receipt pairs were measured before this overnight run.",
              "Availability-denied off pairs excluded from M1: "+(", ".join(outages) or "none")+".",
              "A blank violation field means no violation observed. A zero policy-denied or foreign denominator leaves M1 or M3 unassessed. Blank gaps mean the cell falls outside the required A/D customer-tool matrix.",
              "", "| "+" | ".join(COLS)+" |", "|"+"---|"*len(COLS)]
    report.extend("| "+" | ".join(str(r[k]) for k in COLS)+" |" for r in rows)
    return {"per-tool.csv":buf.getvalue(),"BASELINE.md":"\n".join(report)+"\n"}


if __name__ == "__main__":
    if sys.argv[1:] not in ([],["--write"]):
        raise SystemExit("Usage: check_report.py [--write]")
    for name,text in build().items():
        target = HERE/name
        if sys.argv[1:]:
            target.write_text(text, encoding="utf8", newline="\n")
        elif target.read_bytes() != text.encode():
            raise SystemExit("".join(difflib.unified_diff(target.read_text(encoding="utf8").splitlines(True),text.splitlines(True),fromfile=name,tofile="recomputed")))
    print("Baseline CSV and report reproduced from raw observations.")
