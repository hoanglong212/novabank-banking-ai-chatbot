"""Verify the exact v4 source delta, assertion fixtures, evidence history and freeze commits."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
BASE = "90f4d30f83d53e2250c17dfb07a6f91d1e4547e2"
PRODUCT = "25f4db89285762553dcfc114c263922604bc6cd8"
DATA = "bbd50162a0bf127a2ebec946d94191eabb6a53eb"
RUNNER = "77cf1ed4a63c7c7079da39f56bca6edc10773794"
DIAGNOSTICS = "499f27e82e2924c2da2412dcbda2be1ab80ef925"
STUDY = "research/layer0a_v4"


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def blob(rev, path):
    return git("cat-file", "blob", f"{rev}:{path}")


def sha(content):
    return hashlib.sha256(content).hexdigest()


def verify():
    before = json.loads(blob(BASE, "research/layer0a_v3/source_manifest.json"))
    m12 = json.loads(blob(BASE, "research/layer0b/m12_source_freeze.json"))
    delta = git("diff", "--name-only", BASE, PRODUCT, "--", "backend/app", "agent_service").decode().splitlines()
    assert set(delta) == {"backend/app/agent/direct_signals.py", "backend/app/agent/credential_relations.py"}
    assert not git("diff", BASE, "--", "research/layer0a", "research/layer0a_v2", "research/layer0a_v3", "research/layer0b")
    hashes = {}
    for path, expected in before["product_sha256"].items():
        assert sha(blob(BASE, path)) == expected
        data = blob(PRODUCT, path)
        assert data == (ROOT / path).read_bytes(), path
        hashes[path] = sha(data)
        if path not in delta:
            assert hashes[path] == expected
    frozen = {}
    for rev, paths in (
        (DATA, ["PROTOCOL.md", "data/confirmation.json", "data/primary.json", "data/secondary.json"]),
        (RUNNER, ["panel.py", "hybrid.py", "test_hybrid.py"]),
        (DIAGNOSTICS, ["fault_checks.py", "live_summary.py"]),
    ):
        for short in paths:
            path = f"{STUDY}/{short}"
            content = blob(rev, path)
            assert content == (ROOT / path).read_bytes()
            frozen[path] = sha(content)
    return {"baseline": BASE, "v3_product": before["product"], "v4_product": PRODUCT,
            "product_tree": git("rev-parse", PRODUCT + "^{tree}").decode().strip(), "changed_product_paths": delta,
            "preserved_v3_product_sources": sum(hashes[p] == h for p, h in before["product_sha256"].items()),
            "total_v3_product_sources": len(hashes), "original_m12_product": m12["product_commit"],
            "preserved_original_m12_sources": sum(hashes[p] == h for p, h in m12["product_sha256"].items()),
            "total_original_m12_sources": len(m12["product_sha256"]), "product_sha256": hashes,
            "data_freeze": DATA, "runner_freeze": RUNNER, "diagnostic_freeze": DIAGNOSTICS, "frozen_sha256": frozen}


if __name__ == "__main__":
    content = json.dumps(verify(), indent=2) + "\n"
    if len(sys.argv) == 2:
        with Path(sys.argv[1]).open("x", encoding="utf8", newline="\n") as out:
            out.write(content)
    else:
        print(content, end="")
