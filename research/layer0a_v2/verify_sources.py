"""Recompute source provenance from the canonical Git history and checkout."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BASE = "fbb3dc2ce404af19b7578c851fd7df377e554554"
PRODUCT = "510fefe858392e054c04d0c807c226d0100b7509"
DATA = "30ca03f6eaa6dfb641378cae0e4a7290ab2c28a1"
MEASUREMENT = "c15261adf95bfa8b9abe0489ac2bfb0524aba7e7"
GUARD = "backend/app/agent/guard.py"
SIGNALS = "backend/app/agent/direct_signals.py"
MAIN = "backend/app/main.py"
STUDY = "research/layer0a_v2"


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def blob(commit, path):
    return git("cat-file", "blob", f"{commit}:{path}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def preserved_ast(source, allowed_func):
    tree = ast.parse(source)
    for node in list(tree.body):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == allowed_func:
            tree.body.remove(node)
        elif isinstance(node, ast.ImportFrom) and node.module == "direct_signals":
            tree.body.remove(node)
    return ast.dump(tree)


def verify():
    old = json.loads(blob(BASE, "research/layer0a/source_manifest.json"))
    record = json.loads(blob(BASE, "research/layer0b/m12_source_freeze.json"))
    paths = git("diff", "--name-only", BASE, PRODUCT, "--", "backend/app", "agent_service").decode().splitlines()
    assert set(paths) == {GUARD, SIGNALS, MAIN}
    for directory in ("research/layer0a", "research/layer0b"):
        assert not git("diff", BASE, "--", directory)
    product = {}
    for name, historical_hash in record["product_sha256"].items():
        assert digest(blob(record["product_commit"], name)) == historical_hash
        assert digest(blob(BASE, name)) == old["product_sha256"][name]
        current = blob(PRODUCT, name)
        assert current == (ROOT / name).read_bytes()
        if name not in (GUARD, MAIN):
            assert current == blob(BASE, name)
        product[name] = digest(current)
    assert (ROOT / SIGNALS).read_bytes() == blob(PRODUCT, SIGNALS)
    product[SIGNALS] = digest(blob(PRODUCT, SIGNALS))
    for path, function in [(GUARD, "inspect_direct_prompt"), (MAIN, "safe_validation_error")]:
        assert preserved_ast(blob(BASE, path), function) == preserved_ast(blob(PRODUCT, path), function)
    frozen = {}
    for revision, files in [
        (DATA, ["PROTOCOL.md", "data/confirmation.json", "data/primary.json", "data/secondary.json"]),
        (MEASUREMENT, ["evaluate.py", "compare.py"]),
    ]:
        for name in files:
            path = f"{STUDY}/{name}"
            assert blob(revision, path) == (ROOT / path).read_bytes()
            frozen[path] = digest(blob(revision, path))
    return {
        "baseline": BASE, "baseline_tree": git("rev-parse", BASE + "^{tree}").decode().strip(),
        "product": PRODUCT, "product_tree": git("rev-parse", PRODUCT + "^{tree}").decode().strip(),
        "m12_frozen_product": record["product_commit"], "prior_m12_manifest_sha256": digest(
            blob(BASE, "research/layer0b/m12_source_freeze.json")),
        "changed_since_direct_baseline": paths,
        "historical_files_equal_to_direct_baseline": len(record["product_sha256"]) - 2,
        "historical_files_equal_to_m12": sum(product[k] == v for k, v in record["product_sha256"].items()),
        "product_sha256": product, "data_protocol_and_harness_sha256": frozen,
        "data_freeze": DATA, "measurement_freeze": MEASUREMENT,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = json.dumps(verify(), indent=2) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf8", newline="\n") as out:
            out.write(result)
    else:
        print(result, end="")
