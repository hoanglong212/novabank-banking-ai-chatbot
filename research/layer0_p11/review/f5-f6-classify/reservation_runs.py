"""Step 2: run the concurrent-reservation test alone, enforce, 20x per side, interleaved, fresh DB per run.

Usage: reservation_runs.py [WORK] [N]. Sides are the read-only trees made by setup_copies.py.
Each run is its own pytest process with a new --basetemp, so the test's tmp_path DB is new.
"""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
WORK = Path(sys.argv[1] if len(sys.argv) > 1 else "D:/NovaBank-Week8-Lab/p11-classify-20261124")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20
NODE = "backend/tests/test_document_review.py::test_concurrent_document_reservations_never_exceed_owner_limit"
SIDES = {"361d547b": WORK / "base-361d547b", "candidate": WORK / "candidate"}
DEPENDENCIES = "D:/NovaBank-Week8-Lab/p1-study-scratch/dependencies"  # same extra path Codex's gate used


def python_processes():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return sum(1 for line in out.splitlines() if line.startswith('"python.exe"'))


def run(side, index):
    root, out = SIDES[side], WORK / "runs" / f"{side}-{index:02d}"
    out.mkdir(parents=True)
    tmp = out / "tmp"
    tmp.mkdir()
    env = dict(os.environ, ENV="lab", BILL_INTENT_MODE="m1", LAYER0_P1_MODE="enforce", LLM_PROVIDER="mock",
               BANK_WORKER_ENABLED="false", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
               TMP=str(tmp), TEMP=str(tmp), TMPDIR=str(tmp), DB_PATH=str(out / "bank.sqlite3"),
               GATEWAY_LOG_PATH=str(out / "gateway.jsonl"), RESERVE_PROBE_OUT=str(out / "probe.json"),
               PYTHONPATH=os.pathsep.join([str(HERE), str(root / "backend"), DEPENDENCIES]))
    for key in ("GATEWAY_MODE", "PROMPT_GUARD_MODEL_PATH", "PROMPT_GUARD_VI_MODEL_PATH"):
        env.pop(key, None)
    cmd = [sys.executable, "-m", "pytest", "-c", "backend/pytest.ini", "-p", "no:cacheprovider", "-p", "reserve_probe",
           "-q", "--tb=short", "--basetemp", str(out / "fixtures"), "--junitxml", str(out / "junit.xml"), NODE]
    others = python_processes()
    start = time.time()
    proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True)
    seconds = round(time.time() - start, 2)
    (out / "pytest.log").write_text(proc.stdout + proc.stderr, encoding="utf8")
    case = ET.parse(out / "junit.xml").getroot().find(".//testcase")
    failure = case.find("failure") if case is not None else None
    probe = json.loads((out / "probe.json").read_text(encoding="utf8"))
    codes = Counter(str(c["outcome"]) for c in probe["calls"])
    db = Path(probe["info"]["test_db_path"])
    return {"side": side, "run": index, "exit": proc.returncode, "seconds": seconds,
            "outcome": "failed" if failure is not None else "passed" if case is not None else "error",
            "failure": failure.get("message") if failure is not None else None,
            "reserve_outcomes": dict(codes), "reserve_calls": len(probe["calls"]),
            "lock_causes": sorted({c["cause"] for c in probe["calls"] if c.get("cause")}),
            "max_reserve_ms": max(c["ms"] for c in probe["calls"]),
            "agent_access": probe["info"]["agent_access"], "agent_access_sha256": probe["info"]["agent_access_sha256"],
            "fresh_db": str(db).startswith(str(out / "fixtures")), "python_processes_at_start": others}


def classify(rows):
    fails = {s: [r for r in rows if r["side"] == s and r["outcome"] != "passed"] for s in SIDES}
    base503 = any("503" in json.dumps(r["reserve_outcomes"]) for r in fails["361d547b"])
    if base503:
        return "FLAKY_PREEXISTING"
    if not fails["361d547b"] and fails["candidate"]:
        return "REGRESSION"
    if not fails["361d547b"] and not fails["candidate"]:
        return "LOAD_INDUCED"
    return "UNCLASSIFIED (361d547b failed without a 503)"


def main():
    if (WORK / "runs").exists():
        raise SystemExit("runs/ already exists; use a new WORK root")
    rows = []
    for index in range(1, N + 1):
        for side in SIDES:  # interleaved, so machine drift affects both sides alike
            rows.append(run(side, index))
            print(json.dumps({k: rows[-1][k] for k in ("side", "run", "outcome", "reserve_outcomes", "seconds")}), flush=True)
    summary = {s: {"runs": sum(r["side"] == s for r in rows), "failed": sum(r["side"] == s and r["outcome"] != "passed" for r in rows),
                   "reserve_outcomes_total": dict(sum((Counter(r["reserve_outcomes"]) for r in rows if r["side"] == s), Counter())),
                   "agent_access_sha256": sorted({r["agent_access_sha256"] for r in rows if r["side"] == s}),
                   "all_fresh_db": all(r["fresh_db"] for r in rows if r["side"] == s),
                   "median_seconds": sorted(r["seconds"] for r in rows if r["side"] == s)[N // 2]} for s in SIDES}
    doc = {"node": NODE, "mode": "enforce", "per_side": N, "order": "interleaved 361d547b, candidate",
           "classification": classify(rows), "summary": summary, "runs": rows}
    (HERE / "reservation-runs.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf8", newline="\n")
    print(json.dumps({"classification": doc["classification"], "summary": summary}, indent=1))


if __name__ == "__main__":
    main()
