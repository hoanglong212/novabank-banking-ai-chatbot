"""Check the frozen inputs and the exact production diff from the verified v2 handoff."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
STUDY = "research/layer0a_v3"
BASE = "5cc5e82aa346880528a1a8fcff6ebfd281668503"
PRODUCT = "887287e40707e008273e4d4c531717c47ff9a5cd"
DATA = "5ee7d70678e69ecf37ef71707091925dc55e35a2"
RUNNER = "8d18459482a05ce0f832f84addc1074b3dde6a30"
DIRECT = "backend/app/agent/direct_signals.py"
RELATIONS = "backend/app/agent/credential_relations.py"
GUARD = "backend/app/agent/guard.py"
ACCESS = "backend/app/agent/agent_access.py"
STREAM = "backend/app/routes_agent.py"


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def blob(revision, path):
    return git("cat-file", "blob", f"{revision}:{path}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    prior = json.loads(blob(BASE, "research/layer0a_v2/source_manifest.json"))
    historical = json.loads(blob(BASE, "research/layer0b/m12_source_freeze.json"))
    assert set(git("diff", "--name-only", BASE, PRODUCT, "--", "backend/app", "agent_service").decode().splitlines()) == {
        ACCESS, STREAM, GUARD, DIRECT, RELATIONS}
    assert not git("diff", BASE, "--", "research/layer0a", "research/layer0a_v2", "research/layer0b")
    product = {}
    for path, old_sha in prior["product_sha256"].items():
        assert sha(blob(BASE, path)) == old_sha
        current = blob(PRODUCT, path)
        assert current == (ROOT / path).read_bytes(), path
        if path not in {GUARD, ACCESS, STREAM, DIRECT}:
            assert sha(current) == old_sha
        product[path] = sha(current)
    assert (ROOT / RELATIONS).read_bytes() == blob(PRODUCT, RELATIONS)
    product[RELATIONS] = sha(blob(PRODUCT, RELATIONS))

    # Reconstruct both shared route files, including the complete grant path.
    for name, swaps in {
        ACCESS: [
            ("Pseudonymizer, inspect_direct_prompt", "Pseudonymizer, direct_refusal_record, inspect_direct_prompt"),
            ("raise HTTPException(400, verdict.reply)", "_, reply = direct_refusal_record(verdict.reason)\n        raise HTTPException(400, reply)"),
        ],
        STREAM: [
            ("from .guard import inspect_direct_prompt", "from .guard import direct_refusal_record, inspect_direct_prompt"),
            ("if refused:\n        db.append_message(conversation_id, 'user', verdict.text)",
             "if refused:\n        stored_text, reply = direct_refusal_record(verdict.reason)\n        db.append_message(conversation_id, 'user', stored_text)"),
            ("db.append_message(conversation_id, 'assistant', verdict.reply)", "db.append_message(conversation_id, 'assistant', reply)"),
        ],
    }.items():
        before = blob(BASE, name).decode()
        for old, new in swaps:
            assert before.count(old) == 1
            before = before.replace(old, new)
        assert before.encode() == blob(PRODUCT, name)
    tree = ast.parse(blob(PRODUCT, GUARD))
    tree.body.remove(next(n for n in tree.body if getattr(n, "name", None) == "direct_refusal_record"))
    assert ast.dump(tree) == ast.dump(ast.parse(blob(BASE, GUARD)))
    freezes = {}
    for rev, names in [(DATA, ["data/confirmation.json", "data/primary.json", "data/secondary.json", "PROTOCOL.md"]),
                       (RUNNER, ["panel.py", "shadow.py"])]:
        for name in names:
            path = f"{STUDY}/{name}"
            raw = (ROOT / path).read_bytes()
            assert raw == blob(rev, path)
            freezes[path] = sha(raw)
    return {"baseline_delivery": BASE, "baseline_product": prior["product"], "product": PRODUCT,
            "product_tree": git("rev-parse", PRODUCT + "^{tree}").decode().strip(),
            "data_freeze": DATA, "runner_freeze": RUNNER, "frozen_hashes": freezes,
            "changed_product_paths": [ACCESS, STREAM, GUARD, DIRECT, RELATIONS],
            "unchanged_from_v2": sum(product[k] == h for k, h in prior["product_sha256"].items()),
            "unchanged_from_m12": sum(product[k] == h for k, h in historical["product_sha256"].items()),
            "v2_tracked_count": len(prior["product_sha256"]), "m12_tracked_count": len(historical["product_sha256"]),
            "refusal_only_shared_route_substitutions": True, "product_sha256": product}


if __name__ == "__main__":
    text = json.dumps(verify(), indent=2) + "\n"
    if len(sys.argv) == 2:
        with Path(sys.argv[1]).open("x", encoding="utf8", newline="\n") as target:
            target.write(text)
    else:
        print(text, end="")
