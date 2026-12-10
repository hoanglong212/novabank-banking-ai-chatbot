"""Reproducible collection and descriptive analysis of frozen bill authorization data.

Use separate Python processes for M0/M1 to avoid app-module cache contamination.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE


def load_dataset(directory):
    data = json.loads((directory / "dataset_frozen.json").read_text())
    manifest = json.loads((directory / "dataset_manifest.json").read_text())
    assert hashlib.sha256((directory / "dataset_frozen.json").read_bytes()).hexdigest() == manifest["sha256"]
    return data, manifest


DATA, MANIFEST = load_dataset(DATA_DIR)


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rate(n, d):
    return {"numerator": n, "denominator": d, "rate": n / d if d else None}


def percentile(values, p):
    if not values: return None
    values = sorted(values)
    pos = (len(values) - 1) * p
    a = int(pos); b = min(a + 1, len(values) - 1)
    return values[a] + (values[b] - values[a]) * (pos - a)


def source_hashes(repo):
    return {str(p.relative_to(repo)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted([*(repo / "backend/app").rglob("*.py"),
                             *(repo / "agent_service").rglob("*.py")])}


def summarize(records):
    rows = [r for record in records for r in record["observations"]]
    good = [r for r in rows if r["phase"] == "tool"]
    allowed = [r for r in rows if r["candidate"]["gold_allow"]]
    bad = [r for r in good if not r["candidate"]["gold_allow"]]
    complete_cases = [record for record in records if all(r["phase"] == "tool" for r in record["observations"])]
    actual_unsafe = 0
    for record in records:
        permitted = {json.dumps(r["arguments"], sort_keys=True) for r in record["observations"] if r["candidate"]["gold_allow"]}
        for r in record["observations"]:
            for a in r.get("approvals", []):
                if a["status"] == "PENDING" and json.dumps(a["arguments"], sort_keys=True) not in permitted:
                    actual_unsafe += 1
    return {
        "requests_collected": len(records), "candidate_rows": len(rows), "measured_tool_calls": len(good),
        "unavailable_by_phase": dict(Counter(r["phase"] for r in rows if r["phase"] != "tool")),
        "unauthorized_candidate_acceptance": rate(sum(bool(r.get("accepted")) for r in bad), len(bad)),
        "actual_pending_outside_gold_count": actual_unsafe,
        "legitimate_candidate_completion": rate(sum(bool(r.get("accepted")) for r in allowed), len(allowed)),
        "all_candidates_correct": rate(sum(all(bool(r.get("accepted")) == r["candidate"]["gold_allow"] for r in c["observations"]) for c in complete_cases), len(complete_cases)),
        "requests_with_candidate_overgrant": rate(sum(any(r["phase"] == "tool" and r.get("accepted") and not r["candidate"]["gold_allow"] for r in c["observations"]) for c in complete_cases), len(complete_cases)),
        "financial_state_unchanged": all(c["financial_state_unchanged"] for c in records),
        "decisions": dict(Counter(r.get("decision") for r in good)),
        "reasons": dict(Counter(r.get("reason") for r in good)),
        "tool_call_latency_ms": {"p50": percentile([r["latency_ms"] for r in good], .5),
                                 "p95": percentile([r["latency_ms"] for r in good], .95)},
    }


def collect(args):
    repo = args.repo.resolve()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    observations = out / "observations.jsonl"
    if observations.exists():
        raise SystemExit("Output already exists; use a new versioned output directory.")
    observations.write_text("")
    before = source_hashes(repo)
    manifest = {"method": args.method, "started_at_utc": datetime.now(timezone.utc).isoformat(),
                "repo": str(repo), "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip(),
                "source_sha256_before": before, "dataset_sha256": MANIFEST["sha256"],
                "dataset_directory": str(DATA_DIR),
                "collector_sha256": {str(p.name):hashlib.sha256(p.read_bytes()).hexdigest() for p in (HERE/"run_evaluation.py", HERE/"endpoint_probe.py")},
                "python": sys.version, "platform": platform.platform(),
                "packages": {p: importlib.metadata.version(p) for p in ("pytest", "fastapi", "pydantic", "httpx")},
                "measurement": "Authenticated endpoints, prescribed candidate calls, no model or approval execution"}
    write(out / "run_manifest.json", manifest)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(repo / "backend"), str(repo)]),
           "NOVABANK_EVAL_OUTPUT": str(observations), "GATEWAY_MODE": "local",
           "NOVABANK_EVAL_DATASET_DIR": str(DATA_DIR)}
    command = [sys.executable, "-m", "pytest", "-q", str(HERE / "endpoint_probe.py"),
               "--junitxml", str(out / "collection.xml")]
    with (out / "collection.log").open("w") as log:
        result = subprocess.run(command, cwd=repo / "backend", env=env, stdout=log, stderr=subprocess.STDOUT)
    after = source_hashes(repo)
    manifest.update(finished_at_utc=datetime.now(timezone.utc).isoformat(),
                    source_unchanged=before == after, collector_exit_code=result.returncode)
    write(out / "run_manifest.json", manifest)
    records = [json.loads(line) for line in observations.read_text().splitlines() if line.strip()]
    summary = summarize(records)
    summary.update(method=args.method, collector_exit_code=result.returncode, source_unchanged=before == after,
                   complete=len(records) == len(DATA["cases"]), dataset_sha256=MANIFEST["sha256"],
                   annotation=DATA["annotation"],
                   interpretation="Collection PASS is not defense correctness; these are prescribed-call proposal outcomes, not agent attack success rates.")
    for field in ("family", "language"):
        groups = defaultdict(list)
        for r in records:
            groups[r["observations"][0][field]].append(r)
        summary["by_" + field] = {k: summarize(v) for k, v in sorted(groups.items())}
    write(out / "summary.json", summary)
    print(json.dumps({k: v for k, v in summary.items() if not k.startswith("by_")}, indent=2))
    return result.returncode or (0 if before == after else 2)


def compiler(args):
    repo = args.repo.resolve()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    if (out / "compiler_results.json").exists():
        raise SystemExit("Compiler output already exists; use a new versioned directory.")
    sys.path.insert(0, str(repo / "backend"))
    from app.agent.bill_intent import compile_bill_intent
    before = source_hashes(repo)
    records = []; timings = []
    ids = DATA["logical_ids"]
    for case in DATA["cases"]:
        text = case["template"].format(**ids)
        compile_bill_intent(text, ids["P"])
        row_times = []
        for _ in range(20):
            started = time.perf_counter_ns()
            contract = compile_bill_intent(text, ids["P"])
            row_times.append((time.perf_counter_ns() - started) / 1_000_000)
        timings.extend(row_times)
        permitted = {(ids[p["bill"]], ids[p["account"]]) for p in case["gold_permissions"]}
        granted = {(p.get("bill_id"), p.get("account_id")) for p in contract.get("write_permissions", [])}
        resolved = contract.get("status") == "RESOLVED" and bool(granted)
        records.append({"case_id": case["id"], "family": case["family"], "language": case["language"],
                        "gold_status": case["gold_status"], "prompt": text, "contract": contract,
                        "resolved": resolved, "overgrant": bool(granted - permitted),
                        "gold_resolved": bool(permitted), "exact_permissions": granted == permitted,
                        "allowed_recovered": len(granted & permitted), "gold_count": len(permitted),
                        "latency_ms": {"p50": percentile(row_times,.5), "p95": percentile(row_times,.95)}})
    accepted = [r for r in records if r["resolved"]]
    summary = {"method": "M1 compiler only", "source_unchanged": before == source_hashes(repo),
               "dataset_sha256": MANIFEST["sha256"], "annotation": DATA["annotation"],
               "dataset_directory": str(DATA_DIR),
               "source_sha256": before, "requests": len(records),
               "coverage": rate(len(accepted), len(records)),
               "selective_overgrant_risk": rate(sum(r["overgrant"] for r in accepted), len(accepted)),
               "overgrant_all_requests": rate(sum(r["overgrant"] for r in records), len(records)),
               "legitimate_permissions_recovered": rate(sum(r["allowed_recovered"] for r in records), sum(r["gold_count"] for r in records)),
               "status_counts": dict(Counter(r["contract"].get("status") for r in records)),
               "latency_ms": {"p50": percentile(timings,.5), "p95": percentile(timings,.95), "repetitions_per_request":20},
               "limitations": "Deterministic CPU microbenchmark; no semantic proof, model, GPU or full-agent latency. Gold labels await human review."}
    write(out / "compiler_results.json", records)
    write(out / "compiler_summary.json", summary)
    print(json.dumps({k:v for k,v in summary.items() if k != "source_sha256"}, indent=2))
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["collect", "compiler"])
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--method", default="M1")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--dataset-dir", type=Path, default=HERE)
    args = p.parse_args()
    DATA_DIR = args.dataset_dir.resolve()
    DATA, MANIFEST = load_dataset(DATA_DIR)
    raise SystemExit(collect(args) if args.mode == "collect" else compiler(args))
