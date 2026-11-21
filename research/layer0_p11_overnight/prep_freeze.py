"""Digest the provisional preparation tree. Review, encrypted panel and execution gates are pending."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ORIGINAL = ROOT/"research/layer0_p11/FREEZE.json"
TARGET = HERE/"FREEZE.json"
REVIEW_COPY = HERE/"handoff_packets/reviewer/FREEZE.json"
START = "d7b64d9887fff02957afebbd0d2592645b8f1ee6"
PROTECTED = ["backend/app/agent/task_projection.py","backend/app/agent/agent_access.py",
             "backend/app/routes_agent.py","agent_service","backend/app/agent/policies",
             "backend/app/agent/bill_*.py","backend/app/agent/provenance.py","backend/app/agent/gateway.py",
             "backend/app/agent/guard.py","backend/app/agent/direct_signals.py",
             "backend/app/agent/credential_relations.py","backend/app/database.py","backend/tests"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path):
    return path.relative_to(ROOT).as_posix()


def manifest():
    original = json.loads(ORIGINAL.read_bytes())
    raw = subprocess.check_output(["git","show",START+":"+relative(ORIGINAL)],cwd=ROOT)
    if ORIGINAL.read_bytes() != raw:
        raise ValueError("Inherited manifest differs from baseline")
    files = dict(original["files"])
    for name,h in files.items():
        if sha(ROOT/name) != h:
            raise ValueError("Inherited source differs: "+name)
    subprocess.run(["git","diff","--exit-code",START,"--",*PROTECTED],cwd=ROOT,check=True)
    exemptions = {TARGET,REVIEW_COPY,HERE/"PROGRESS.md",HERE/"DECISIONS.md",HERE/"README.md",
                  HERE/"raw/freeze-check.txt",HERE/"raw/audit.txt"}
    paths = set([ORIGINAL])
    for folder in (ROOT/"research/layer0_p11_preflight",HERE):
        paths.update(p for p in folder.rglob("*") if p.is_file() and p not in exemptions
                     and "__pycache__" not in p.parts and p.suffix != ".pyc")
    for p in paths:
        files[relative(p)] = sha(p)
    return {"state":"PROVISIONAL_PREPARATION","start_commit":START,"confirmation":original["confirmation"],
            "inherited_manifest_sha256":sha(ORIGINAL),"files":files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=["write","check"])
    parser.add_argument("--anchor")
    args = parser.parse_args()
    if args.operation == "write" and args.anchor:
        parser.error("Use check to verify a Git anchor")
    data = (json.dumps(manifest(),indent=2,sort_keys=True)+"\n").encode()
    if args.operation == "write":
        TARGET.write_bytes(data)
        if REVIEW_COPY.parent.exists():
            REVIEW_COPY.write_bytes(data)
        return
    if TARGET.read_bytes() != data or REVIEW_COPY.parent.exists() and REVIEW_COPY.read_bytes() != data:
        raise ValueError("Provisional file inventory or reviewer copy differs")
    if args.anchor and data != subprocess.check_output(["git","show",args.anchor+":"+relative(TARGET)],cwd=ROOT):
        raise ValueError("Preparation manifest differs from named Git anchor")
    print("Provisional file integrity verified.",sha(TARGET))
    print("Confirmation commitment pending. No acceptance gate assessed.")


if __name__ == "__main__":
    main()
