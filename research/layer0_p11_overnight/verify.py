"""Verify an unextracted handoff ZIP against its complete member manifest."""
from hashlib import sha256
import json
from pathlib import PurePosixPath
import sys
import zipfile


def verify(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if len(names) != len(set(n.casefold() for n in names)):
            raise ValueError("Duplicate member")
        for n in names:
            p = PurePosixPath(n)
            if p.is_absolute() or ".." in p.parts or "\\" in n or ":" in n or n != p.as_posix():
                raise ValueError("Invalid member path")
        manifest = json.loads(z.read("MANIFEST.json"))
        files = manifest["files"]
        if set(names) != set(files) | {"MANIFEST.json"} or "MANIFEST.json" in files:
            raise ValueError("Manifest membership mismatch")
        for name,expected in files.items():
            if sha256(z.read(name)).hexdigest() != expected:
                raise ValueError("Member differs: "+name)
        print("Verified ZIP members:",len(files),"plus MANIFEST.json")
        print("Delivery revision:",manifest["delivery_commit"])


if __name__ == "__main__":
    verify(sys.argv[1])
