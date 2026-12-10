"""Build the handoff from a clean local preparation branch into a new external path."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from prep_freeze import HERE, ROOT, START
from verify import verify


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)


def package(dest):
    if dest.is_relative_to(ROOT) or dest.exists():
        raise ValueError("Use a new ZIP outside the worktree")
    branch = git("symbolic-ref","HEAD").decode().strip()
    if branch != "refs/heads/research/layer0-p11" or git("status","--porcelain"):
        raise ValueError("Expected clean local research branch")
    head = git("rev-parse","HEAD").decode().strip()
    subprocess.run([sys.executable,str(HERE/"prep_freeze.py"),"check","--anchor",head],check=True)
    subprocess.run([sys.executable,str(HERE/"check_report.py")],check=True)
    names = git("ls-files","-z","--",HERE.relative_to(ROOT).as_posix()).decode().split("\0")
    files = {p.relative_to(HERE).as_posix():p for name in names if name for p in [ROOT/name]}
    for profile in "ABCD":
        name = "backend/app/agent/policies/"+profile+".json"
        files[name] = ROOT/name
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp)/"research.bundle"
        git("bundle","create",str(bundle),branch,"^"+START)
        git("bundle","verify",str(bundle))
        if git("bundle","list-heads",str(bundle)).decode().split() != [head,branch]:
            raise ValueError("Unexpected bundle head")
        files[bundle.name] = bundle
        manifest = {"format":"sha256-every-member-except-manifest","required_commit":START,"delivery_commit":head,
                    "files":{k:sha256(v.read_bytes()).hexdigest() for k,v in sorted(files.items())}}
        with zipfile.ZipFile(dest,"x",compression=zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted(files.items()):
                z.write(v,k)
            z.writestr("MANIFEST.json",json.dumps(manifest,indent=2,sort_keys=True)+"\n")
    verify(dest)
    print("ZIP SHA-256",sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    package(Path(sys.argv[1]).resolve())
