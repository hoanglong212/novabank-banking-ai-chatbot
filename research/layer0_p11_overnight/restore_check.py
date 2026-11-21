"""Verify the incremental bundle and the provisional manifest in a fresh exact-byte checkout."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from verify import verify


def restore(archive):
    verify(archive)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        bank = folder/"clean"
        with zipfile.ZipFile(archive) as z:
            meta = json.loads(z.read("MANIFEST.json"))
            bundle = folder/"research.bundle"
            bundle.write_bytes(z.read("research.bundle"))
        # The local repository supplies prerequisite objects without modifying its refs.
        subprocess.run(["git","clone","--quiet","--shared","--no-checkout",".",str(bank)],check=True)
        def git(*cmd):
            return subprocess.check_output(["git","-C",str(bank),*cmd])
        git("config","core.autocrlf","false")
        git("checkout","-q","--detach",meta["required_commit"])
        git("bundle","verify",str(bundle))
        git("fetch","-q",str(bundle),"refs/heads/research/layer0-p11")
        git("checkout","-q","--detach","FETCH_HEAD")
        if git("rev-parse","HEAD").decode().strip()!=meta["delivery_commit"]:
            raise ValueError("Bundle restored the wrong commit")
        p = bank/"research/layer0_p11_overnight"
        subprocess.run([sys.executable,str(p/"prep_freeze.py"),"check","--anchor","HEAD"],cwd=bank,check=True)
        subprocess.run([sys.executable,str(p/"audit.py")],cwd=bank,check=True)
        print("Bundle restored. Committed freeze and audit reproduced.")


if __name__ == "__main__":
    restore(Path(sys.argv[1]))
