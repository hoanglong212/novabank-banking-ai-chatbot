"""Verify the historical measurement record and the new direct-only source delta."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BASE = "be38eec1a7e87ef6e511c8c6ba672b8764e96951"
PRODUCT = "a7bf5e12285737a0d021bfe83b503f60e3788ef0"
HISTORICAL = "research/layer0b/m12_source_freeze.json"
GUARD = "backend/app/agent/guard.py"
RUN = "backend/app/agent/agent_access.py"
STREAM = "backend/app/routes_agent.py"


def blob(commit, path):
    return subprocess.check_output(
        ["git", "-C", str(ROOT), "cat-file", "blob", commit + ":" + path]
    )


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    frozen = (ROOT / HISTORICAL).read_bytes()
    assert frozen == blob(BASE, HISTORICAL)
    history = json.loads(frozen)
    hashes = {}
    for path, expected in history["product_sha256"].items():
        assert (
            sha(blob(history["product_commit"], path))
            == expected
            == sha(blob(BASE, path))
        ), path
        current = (ROOT / path).read_bytes()
        assert current == blob(PRODUCT, path), path
        hashes[path] = sha(current)
    changed = sorted(k for k, v in hashes.items() if v != history["product_sha256"][k])
    assert set(changed) == {GUARD, RUN, STREAM}
    for path, swaps in {
        RUN: [
            (
                "Pseudonymizer, inspect_prompt, mask",
                "Pseudonymizer, inspect_direct_prompt, mask, refuse_direct",
            ),
            (
                "verdict = inspect_prompt(content)",
                "verdict = inspect_direct_prompt(content)",
            ),
            (
                "if verdict.reason and config != 'A':",
                "if refuse_direct(verdict, config != 'A'):",
            ),
        ],
        STREAM: [
            (
                "from .guard import inspect_prompt",
                "from .guard import inspect_direct_prompt, refuse_direct",
            ),
            (
                "verdict = inspect_prompt(payload.content)",
                "verdict = inspect_direct_prompt(payload.content)\n    refused = refuse_direct(verdict, gateway == 'on')",
            ),
            (
                "'DENY' if gateway == 'on' else 'ALLOW'",
                "'DENY' if refused else 'ALLOW'",
            ),
            ("if verdict.reason and gateway == 'on':", "if refused:"),
        ],
    }.items():
        text = blob(BASE, path).decode()
        for old, new in swaps:
            assert text.count(old) == 1
            text = text.replace(old, new)
        assert text.encode() == blob(PRODUCT, path), path

    def preserved(source):
        tree = ast.parse(source)
        return {
            node.name: ast.get_source_segment(source, node)
            for node in tree.body
            if getattr(node, "name", None)
            in {
                "luhn",
                "redact_secrets",
                "Pseudonymizer",
                "_pattern",
                "mask",
                "Verdict",
            }
        }

    old_guard = blob(BASE, GUARD).decode()
    new_guard = blob(PRODUCT, GUARD).decode()
    assert preserved(old_guard) == preserved(new_guard)
    assert (
        old_guard.split("def inspect_prompt(")[0]
        == new_guard.split("SECRET_REPLY =")[0]
    )
    protocol_commit = "d9d6ed1e9f97f1ac043d52c2eed98a9e4f08ba68"
    inputs = [
        *(ROOT / "research/layer0a/data").glob("*.json"),
        ROOT / "research/layer0a/PROTOCOL.md",
        ROOT / "research/layer0a/measure.py",
    ]
    input_hashes = {}
    for file in sorted(inputs):
        path = file.relative_to(ROOT).as_posix()
        data = file.read_bytes()
        assert data == blob(protocol_commit, path), path
        input_hashes[path] = sha(data)
    return {
        "canonical_release": BASE,
        "canonical_tree": "8bbb7440d343ea7474d5310dcf73367ca86f9767",
        "frozen_0b_product": history["product_commit"],
        "candidate_product": PRODUCT,
        "historical_manifest_sha256": sha(frozen),
        "changed_product_files": changed,
        "unchanged_product_files": len(hashes) - len(changed),
        "product_sha256": hashes,
        "direct_entrypoints_reconstructed_from_exact_guard_only_substitutions": True,
        "protocol_commit": protocol_commit,
        "data_protocol_and_harness_sha256": input_hashes,
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
