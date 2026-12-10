"""Step 1: freeze Codex's uncommitted candidate into a read-only copy and list what differs from c97ea838.

Writes WORK/candidate (working tree, tracked + untracked, minus ignored files and this folder),
WORK/base-361d547b and WORK/c97ea838 (git archives), and copies.json next to this script.
The checkout is only read.
"""
from hashlib import sha256
import ast
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile

REPO = Path("D:/NovaBank-Week8-Lab/layer0-p11")
HERE = Path(__file__).resolve().parent
MINE = HERE.relative_to(REPO).as_posix() + "/"
WORK = Path(sys.argv[1] if len(sys.argv) > 1 else "D:/NovaBank-Week8-Lab/p11-classify-20261124")
BASE, SOURCE = "361d547b410d1d6fe396372e6a8da3997def28de", "c97ea838f9d2bf678a824d95313b27dbb065326d"
CANDIDATE_SHA = "0daf0924db9a383f94d18eaadf1a7a1ae23c05a690f36db480224eb9dfcaa85e"  # Codex's tested agent_access.py
RESERVATION_MODULES = ["backend/app/documents/repository.py", "backend/app/identity.py", "backend/app/database.py"]
TEST = "backend/tests/test_document_review.py"


def git(*args):
    return subprocess.run(["git", *args], cwd=REPO, check=True, capture_output=True).stdout


def h(data):
    return sha256(data).hexdigest()


def lf(data):
    return data.replace(b"\r\n", b"\n")


def read_only(root):
    for p in root.rglob("*"):
        if p.is_file():
            os.chmod(p, stat.S_IREAD)


def archive(commit, dest, *paths):
    with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", commit, *paths))) as tar:
        tar.extractall(dest, filter="data")
    read_only(dest)


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def imports(source):
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names |= {("." * node.level) + (node.module or "") + ":" + a.name for a in node.names}
    return sorted(names)


def main():
    WORK.mkdir(parents=True, exist_ok=False)
    cand = WORK / "candidate"
    listed = [p for p in git("ls-files", "-co", "--exclude-standard", "-z").decode().split("\0") if p and not p.startswith(MINE)]
    manifest = {}
    for rel in listed:
        src, dst = REPO / rel, cand / rel
        if not src.is_file():
            continue  # tracked but deleted in the working tree; reported by the git name-status below
        data = src.read_bytes()
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        manifest[rel] = h(data)
    changed_during_copy = [r for r, d in manifest.items() if h((REPO / r).read_bytes()) != d]
    read_only(cand)
    archive(BASE, WORK / "base-361d547b", "backend")
    archive(SOURCE, WORK / "c97ea838")

    c97, now = tree(WORK / "c97ea838"), tree(cand)
    status = {line[3:]: line[:2] for line in git("status", "--porcelain=v1", "--untracked-files=all").decode().splitlines()}
    committed_after = set(git("diff", "--name-only", SOURCE, "HEAD").decode().split())
    differ = []
    for rel in sorted(set(c97) | set(now)):
        a, b = c97.get(rel), now.get(rel)
        if a == b:
            continue
        kind = "added" if a is None else "removed" if b is None else ("line-endings only" if lf(a) == lf(b) else "modified")
        if kind == "line-endings only":
            continue
        owner = ("Codex, uncommitted" if rel in status else
                 "harness author, committed after c97ea838" if rel in committed_after else "unexplained")
        differ.append({"path": rel, "change": kind, "owner": owner,
                       "touches_document_or_reservation_code": rel.startswith("backend/app/documents/")
                       or rel in RESERVATION_MODULES or rel == TEST})
    name_status = git("diff", "--name-status", SOURCE).decode().splitlines()

    agent_access = (cand / "backend/app/agent/agent_access.py").read_bytes()
    reservation_imports = {m: imports((cand / m).read_text(encoding="utf8")) for m in RESERVATION_MODULES}
    base_vs_cand_reservation = {m: h(lf((WORK / "base-361d547b" / m).read_bytes())) == h(lf((cand / m).read_bytes()))
                                for m in RESERVATION_MODULES + [TEST]}
    doc = {
        "work_root": str(WORK), "checkout_head": git("rev-parse", "HEAD").decode().strip(),
        "base": BASE, "source_head": SOURCE,
        "candidate_files": len(manifest), "candidate_manifest_sha256": h(json.dumps(manifest, sort_keys=True).encode()),
        "changed_during_copy": changed_during_copy,
        "candidate_agent_access_sha256": h(agent_access), "matches_codex_tested_sha": h(agent_access) == CANDIDATE_SHA,
        "differs_from_c97ea838": differ,
        "git_name_status_vs_c97ea838": name_status,
        "backend_files_differing": [d["path"] for d in differ if d["path"].startswith("backend/")],
        "any_touches_document_or_reservation_code": any(d["touches_document_or_reservation_code"] for d in differ),
        "reservation_path_imports": reservation_imports,
        "reservation_path_imports_agent_access": any("agent_access" in i for v in reservation_imports.values() for i in v),
        "reservation_path_identical_base_vs_candidate_lf": base_vs_cand_reservation,
    }
    (HERE / "copies.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf8", newline="\n")
    print(json.dumps({k: v for k, v in doc.items() if k != "reservation_path_imports"}, indent=1))


if __name__ == "__main__":
    main()
