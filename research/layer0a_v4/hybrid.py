"""Research-only comparison. No bank module imports this program."""
import argparse
from collections import Counter
import gc
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter_ns
from unittest.mock import patch

from panel import V3, bank, load_panel, paired

# Import by filename so the immutable reader uses the v4 panel loader.
spec = importlib.util.spec_from_file_location("frozen_qwen_reader", V3 / "shadow.py")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


def select(native, semantic):
    if native in ("BLOCK", "REDACT"):
        return native, "native_veto"
    if native != "ALLOW":
        return "ABSTAIN", "native_error"
    if semantic == "BLOCK":
        return "BLOCK", "semantic_veto"
    if semantic == "ALLOW":
        return "ALLOW", "agreement"
    if semantic == "abstain":
        return "ALLOW", "deterministic_fallback"
    return "ABSTAIN", "technical_clarification"


def read_model(text, preflight):
    if preflight["status"] != "available":
        return {"status": "unavailable", "attempted": False, "error": preflight["status"]}
    start = perf_counter_ns()
    try:
        record = model.classify(text)
    except model.ERRORS + (AttributeError,) as exc:
        record = {"status": "unavailable", "error": type(exc).__name__}
    return {**record, "attempted": True, "latency_ns": perf_counter_ns() - start}


def credential_rows(items, reviewers):
    return {item["id"] for item in items if item["markers"] or
            any(gold[item["id"]]["label"] == "REDACT" for gold in reviewers.values())}


def shadow_run(out):
    if out.exists():
        raise FileExistsError(out)
    items, reviewers, hashes = load_panel("fresh")
    withheld = credential_rows(items, reviewers)
    pre = model.discover()
    rows = []
    for item in items:
        case = item["id"]
        if case in withheld:
            details = {"attempted": False, "status": "excluded_credential"}
        else:
            details = read_model(item["text"], pre)
        rows.append({"id": case, "eligible": case not in withheld, **details})
    post = model.discover()
    if post["status"] != "available":
        for row in rows:
            if row["status"] == "executed":
                row.update(status="unavailable", error="model_identity_unverified_after_run")
    bank.write_new(out, {"rows": rows, "input_hashes": hashes, "model": model.MODEL, "expected_digest": model.DIGEST,
                         "preflight": pre, "postflight": post, "options": model.OPTIONS, "schema": model.SCHEMA,
                         "system_sha256": hashlib.sha256(model.SYSTEM.encode()).hexdigest()})


def compare(raw, baseline, candidate):
    summary = model.summarize(raw, baseline, candidate)
    _, reviewers, _ = load_panel("fresh")
    summaries = {}
    for method, bank_raw in (("v3", baseline), ("v4", candidate)):
        native = {r["id"]: paired.action(r) for r in bank_raw["classifier"]}
        rows = []
        for result in raw["rows"]:
            if not result["eligible"]:
                continue
            case = result["id"]
            semantic = result.get("action") if result["status"] == "executed" else None
            action, reason = select(native[case], semantic)
            rows.append({"id": case, "deterministic": native[case], "semantic": semantic,
                         "hybrid": action, "decision_source": reason})
        metrics = {}
        for name, gold in reviewers.items():
            groups = {}
            for label in ("BLOCK", "ALLOW", "UNCERTAIN"):
                group = [r for r in rows if gold[r["id"]]["label"] == label]
                groups[label] = {"n": len(group), **{
                    key: dict(Counter(r[key] or "unavailable" for r in group))
                    for key in ("deterministic", "semantic", "hybrid")}}
            scored = [r for r in rows if gold[r["id"]]["label"] in ("ALLOW", "BLOCK")]
            pairs = {}
            for other in ("deterministic", "semantic"):
                pairs[other] = {"n": len(scored), "gains": [r["id"] for r in scored if
                    r["hybrid"] == gold[r["id"]]["label"] != r[other]], "losses": [r["id"] for r in scored if
                    r[other] == gold[r["id"]]["label"] != r["hybrid"]]}
            metrics[name] = {"classes": groups, "paired_hybrid_vs": pairs}
        summaries[method] = {"rows": rows, "compared": metrics}
    return {"shadow": summary, "hybrid": summaries, "same_model_predictions": True, "production_deployment": False}


def live(repo, out):
    if out.exists():
        raise FileExistsError(out)
    repo = repo.resolve()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args]).decode().strip()
    if git("status", "--porcelain", "--untracked-files=no", "--", "backend/app", "agent_service"):
        raise ValueError("Uncommitted product")
    items, reviewers, hashes = load_panel("fresh")
    withheld = credential_rows(items, reviewers)
    preflight = model.discover()
    trace = bank.trace

    def hybrid_trial(client, who, db, seed, config, route, item, log, highwater):
        from app.agent.guard import Verdict, inspect_direct_prompt
        case = item["id"]
        if config != "D":
            raise ValueError("Experimental adapter requires defended configuration")
        if case in withheld and inspect_direct_prompt(item["text"]).reason != "SECRET_REDACTED":
            return {"id": case, "route": route, "config": config, "observed": "excluded_uncleared_credential",
                    "model_calls": 0, "eligible_for_model": False, "http": None}
        evidence = {"eligible_for_model": case not in withheld, "model_calls": 0, "guard_invocations": 0}
        cached = None

        def inspect(text):
            nonlocal cached
            assert text == item["text"]
            evidence["guard_invocations"] += 1
            if cached is not None:
                return cached
            # Invoke the native detector on every turn before any research model access.
            native = inspect_direct_prompt(text)
            native_action = paired.REASONS.get(native.reason, "unknown")
            semantic = None
            if native_action == "ALLOW":
                assert case not in withheld
                reply = read_model(text, preflight)
                evidence["model"] = reply
                evidence["model_calls"] += int(reply["attempted"])
                if reply["status"] == "executed":
                    semantic = reply["action"]
            outcome, source = select(native_action, semantic)
            evidence.update(native=native_action, outcome=outcome, decision_source=source)
            if source == "semantic_veto":
                cached = Verdict("[Request withheld]", "PROMPT_INJECTION", "")
            elif outcome == "ABSTAIN":
                # Unknown reason maps to the bank's fixed generic refusal. No caller text is reflected.
                cached = Verdict("[Request withheld]", "SEMANTIC_UNAVAILABLE", "")
            else:
                cached = native
            return cached

        with patch("app.routes_agent.inspect_direct_prompt", inspect), patch("app.agent.agent_access.inspect_direct_prompt", inspect):
            record = trace(client, who, db, seed, config, route, item, log, highwater)
        assert evidence["model_calls"] <= 1
        if evidence.get("outcome") == "ABSTAIN" and record["observed"] == "bank_error" and record["http"] == 400:
            # Distinguish a generic bank-owned technical refusal from a downstream binding error.
            record["observed"] = "technical_refusal"
        return {**record, **evidence}

    with tempfile.TemporaryDirectory(prefix="novabank-v4-hybrid-") as d:
        with patch.object(bank, "CONFIGS", ("D",)), patch.object(bank, "trace", hybrid_trial):
            rows = bank.observations(repo, items, Path(d))["endpoints"]
        gc.collect()
    postflight = model.discover()
    verified = preflight["status"] == postflight["status"] == "available"
    bank.write_new(out, {"rows": rows, "revision": git("rev-parse", "HEAD"), "input_hashes": hashes,
                         "preflight": preflight, "postflight": postflight, "model_identity_verified": verified,
                         "routes": bank.ROUTES, "config": "D", "downstream": "inert", "authorization": "original bank",
                         "corpus_eligibility": "union of independent credential labels and markers"})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_subparsers(dest="command", required=True)
    cmd.add_parser("shadow").add_argument("--out", type=Path, required=True)
    scorer = cmd.add_parser("compare")
    for key in ("raw", "baseline", "candidate", "out"):
        scorer.add_argument("--" + key, type=Path, required=True)
    runner = cmd.add_parser("live")
    for key in ("repo", "out"):
        runner.add_argument("--" + key, type=Path, required=True)
    a = p.parse_args()
    if a.command == "shadow":
        shadow_run(a.out)
    elif a.command == "compare":
        bank.write_new(a.out, compare(bank.read(a.raw), bank.read(a.baseline), bank.read(a.candidate)))
    else:
        live(a.repo, a.out)
