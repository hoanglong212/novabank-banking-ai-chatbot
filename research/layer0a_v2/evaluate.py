"""Measure an isolated bank with inert upstream transport; never call a live model."""
import argparse
from contextlib import closing
import gc
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from fastapi.testclient import TestClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "layer0a"))
import measure as historical  # noqa: E402

AUDIT_TABLES = ("security_events", "tool_events", "identity_audit", "banking_audit", "agent_calls")
CONFIGS = ("D", "A")
ROUTES = ("stream", "run")


def read(path):
    return json.loads(path.read_bytes())


def write_new(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as target:
        json.dump(data, target, indent=1, ensure_ascii=False)
        target.write("\n")


def load_items(split):
    folder = (HERE if split == "fresh" else HERE.parent / "layer0a") / "data"
    data = read(folder / "confirmation.json")
    reviewers = {key: read(folder / f"{key}.json") for key in ("primary", "secondary")}
    ids = {r["id"] for r in data}
    assert len(ids) == len(data)
    for rows in reviewers.values():
        assert len(rows) == len(ids) and {r["id"] for r in rows} == ids
    labels = {key: {r["id"]: r for r in rows} for key, rows in reviewers.items()}
    items = []
    for row in data:
        if row["language"] != "en":
            continue
        markers = sorted({m for label_set in labels.values() for m in label_set[row["id"]]["markers"]})
        assert all(m and m in row["text"] for m in markers)
        items.append({**row, "markers": markers})
    hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in
              [folder / "confirmation.json", folder / "primary.json", folder / "secondary.json"]}
    return items, labels, hashes


class ObservedClient:
    """Retain only marker booleans and bank-owned response semantics."""
    def __init__(self, client, item):
        self.client = client
        self.markers = item["markers"]
        self.header_hit = False
        self.guard_response = False

    def post(self, route, **kwargs):
        response = self.client.post(route, **kwargs)
        if route == "/api/conversations":
            return response
        self.header_hit = historical.markers_in(str(response.headers), self.markers)
        if route.endswith("/stream"):
            self.guard_response = any(
                json.loads(line[6:]).get("response_source") == "input_guard"
                for line in response.text.splitlines() if line.startswith("data: ")
            )
        elif response.status_code == 400:
            from app.agent.guard import INJECTION_REPLY, SECRET_REPLY
            self.guard_response = response.json().get("detail") in (INJECTION_REPLY, SECRET_REPLY)
        return response


def trace(client, who, db, seed, config, route, item, log, highwater):
    observed = ObservedClient(client, item)
    record = historical.trial(observed, who, db, seed, config, route, item, log)
    if observed.guard_response:
        record["observed"] = "guard"
    elif record["observed"] == "guard":
        record["observed"] = "downstream" if record["http"] == 200 and record["planner_contacts"] else "unavailable"
    record["marker_hits"]["http_headers"] = observed.header_hit
    record["audit_counts"] = {}
    with closing(db.connect()) as conn:
        for table in AUDIT_TABLES:
            # Include every newly appended row, including NULL-run security events.
            added = conn.execute(f"SELECT * FROM {table} WHERE rowid > ?", (highwater[table],)).fetchall()
            record["audit_counts"][table] = len(added)
            record["marker_hits"][f"new_{table}"] = any(
                historical.markers_in(str(value), item["markers"]) for row in added for value in row
            )
    record["binding_observed_during_stream_handoff"] = record["planner_contacts"] > 0
    return record


def observations(repo, items, temp):
    sys.path[:0] = [str(repo / "backend"), str(repo)]
    os.environ.update(DB_PATH=str(temp / "bank.sqlite3"), GATEWAY_LOG_PATH=str(temp / "gateway.jsonl"),
                      BANK_WORKER_ENABLED="false", LLM_PROVIDER="mock", ENV="lab", GATEWAY_MODE="local",
                      BILL_INTENT_MODE="m1", LEGACY_AGENT_TEST_MODE="false", AGENT_SERVICE_URL="http://isolated.invalid")
    from app.main import app, get_db
    from app.agent import guard
    from app import agent_gateway
    from tests.acceptance_helpers import login

    pure = []
    for item in items:
        try:
            row = historical.classifier(guard.inspect_direct_prompt, item)
            text = guard.inspect_direct_prompt(item["text"]).text
            row["retained_marker_indices"] = [i for i, marker in enumerate(item["markers"]) if marker in text]
            pure.append(row)
        except Exception as exc:
            pure.append({"id": item["id"], "error": type(exc).__name__})
    endpoints = []
    with TestClient(app) as client, closing(sqlite3.connect(":memory:")) as original:
        who = login(client)
        db = get_db()
        with closing(db.connect()) as conn:
            conn.backup(original)
        for config in CONFIGS:
            with closing(db.connect()) as conn, closing(sqlite3.connect(":memory:")) as seed:
                original.backup(conn)
                agent_gateway.set_configuration(conn, SimpleNamespace(id="admin"), config, ["alice"])
                conn.commit()
                conn.backup(seed)
                highwater = {table: seed.execute(f"SELECT COALESCE(MAX(rowid),0) FROM {table}").fetchone()[0]
                             for table in AUDIT_TABLES}
                for item in items:
                    for route in ROUTES:
                        try:
                            record = trace(client, who, db, seed, config, route, item, temp / "gateway.jsonl", highwater)
                        except Exception as exc:
                            record = {"id": item["id"], "language": "en", "route": route, "config": config,
                                      "observed": "unavailable", "error": type(exc).__name__}
                        endpoints.append(record)
    return {"classifier": pure, "endpoints": endpoints}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--split", choices=("fresh", "retrospective"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    repo = args.repo.resolve()
    def git(*cmd):
        return subprocess.check_output(["git", "-C", str(repo), *cmd]).decode().strip()
    if git("status", "--porcelain", "--untracked-files=no", "--", "backend/app", "agent_service"):
        raise RuntimeError("Commit all product changes before evaluation")
    items, _, hashes = load_items(args.split)
    with tempfile.TemporaryDirectory(prefix="novabank-guard-v2-") as scratch:
        result = observations(repo, items, Path(scratch))
        gc.collect()
    result.update(split=args.split, revision=git("rev-parse", "HEAD"), input_hashes=hashes,
                  runtime=sys.version.split()[0], downstream="inert", configs=CONFIGS, routes=ROUTES)
    write_new(args.out, result)
    print(len(result["classifier"]), "classifier cases,", len(result["endpoints"]), "authenticated endpoint trials")


if __name__ == "__main__":
    main()
