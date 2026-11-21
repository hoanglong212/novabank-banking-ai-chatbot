"""Hash the study inventory, enforce a sealed commitment and check against a Git anchor."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREFIX = HERE.relative_to(ROOT).as_posix()
MANIFEST = HERE/"FREEZE.json"
BASE = "c586f9b628e27c2fbc9d43becc68ef2c157ad6a5"


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1<<20), b""):
            h.update(block)
    return h.hexdigest()


def inventory():
    paths = set()
    # Historical source objects have fixed revisions. Use the actual checked-out
    # bytes for measurements and detect subsequent changes to those same files.
    inherited = ["backend/tests","backend/pytest.ini","backend/app/agent/policies",
                 "research/layer0a","research/layer0a_v2","research/layer0a_v3","research/layer0a_v4",
                 "research/layer0_context","research/layer0_p1"]
    raw = subprocess.check_output(["git","ls-tree","-r","--name-only","-z",BASE,"--",*inherited],cwd=ROOT)
    for name in raw.decode().strip("\0").split("\0"):
        paths.add(ROOT/name)
    # Source and protocols prepared for P1.1 are included even before git add.
    for path in HERE.iterdir():
        if path.is_file() and path.suffix in (".py",".md",".json") and path.name not in (
                "FREEZE.json","REVIEW.md","REPORT.md"):
            paths.add(path)
    evidence = HERE / "baseline_v1"
    if evidence.exists():
        paths.update(p for p in evidence.iterdir() if p.is_file())
    return {p.relative_to(ROOT).as_posix():digest(p) for p in sorted(paths)}


def write(manifest, target):
    with target.open("x",encoding="utf8",newline="\n") as stream:
        stream.write(json.dumps(manifest,indent=2,sort_keys=True)+"\n")


def check_files(manifest):
    actual = inventory()
    if actual != manifest["files"]:
        keys = sorted(n for n in actual.keys() | manifest["files"].keys() if actual.get(n) != manifest["files"].get(n))
        raise ValueError(f"Frozen file differences: {keys}")


def verify_anchor(commit):
    path = PREFIX+"/FREEZE.json"
    anchored = subprocess.check_output(["git","show",commit+":"+path],cwd=ROOT)
    if MANIFEST.read_bytes() != anchored:
        raise ValueError("Manifest differs from the named Git commit")
    return json.loads(anchored)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd",required=True)
    sub.add_parser("draft")
    revise = sub.add_parser("revise-draft")
    revise.add_argument("--anchor", required=True)
    revise.add_argument("--out", required=True, type=Path)
    check = sub.add_parser("check")
    check.add_argument("--anchor",required=True)
    check.add_argument("--draft-ok",action="store_true")
    check.add_argument("--ciphertext",type=Path)
    check.add_argument("--plaintext",type=Path)
    check.add_argument("--review-commit")
    check.add_argument("--product-commit")
    seal = sub.add_parser("seal")
    seal.add_argument("--anchor",required=True)
    seal.add_argument("--ciphertext",type=Path,required=True)
    seal.add_argument("--cipher-sha",required=True)
    seal.add_argument("--plain-sha",required=True)
    seal.add_argument("--author",required=True)
    seal.add_argument("--attestation",required=True)
    seal.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    if args.cmd == "draft":
        write({"format":"p11-freeze-1","baseline":BASE,"state":"PROVISIONAL",
               "confirmation":{"ciphertext_sha256":None,"plaintext_sha256":None,"author":None,"attestation":None},
               "files":inventory()},MANIFEST)
        return
    manifest = verify_anchor(args.anchor)
    if args.cmd == "revise-draft":
        if manifest["state"] != "PROVISIONAL" or any(manifest["confirmation"].values()):
            raise ValueError("Only a provisional manifest with an empty commitment can be revised")
        manifest.update(files=inventory(), prior_provisional_commit=args.anchor)
        write(manifest, args.out)
        return
    check_files(manifest)
    if args.cmd == "seal":
        if manifest["state"] != "PROVISIONAL":
            raise ValueError("Only an anchored provisional manifest can receive its first commitment")
        if not re.fullmatch("[0-9a-f]{64}",args.plain_sha) or digest(args.ciphertext) != args.cipher_sha:
            raise ValueError("Invalid ciphertext digest or plaintext commitment")
        if not args.author.strip() or not args.attestation.strip():
            raise ValueError("Author identity and authorship statement are required")
        manifest.update(state="SEALED",confirmation={"ciphertext_sha256":args.cipher_sha,"plaintext_sha256":args.plain_sha,
                        "author":args.author,"attestation":args.attestation})
        write(manifest,args.out)
        return
    if manifest["state"] != "SEALED":
        if not args.draft_ok or args.plaintext or args.ciphertext or args.review_commit or args.product_commit:
            raise ValueError("Confirmation commitment pending. Checkpoint 2 is unavailable.")
        print(f"Provisional file integrity only: {len(manifest['files'])} files matched.")
        return
    if args.ciphertext is None or digest(args.ciphertext) != manifest["confirmation"]["ciphertext_sha256"]:
        raise ValueError("Ciphertext missing or mismatched")
    if args.product_commit and (not args.review_commit or not args.plaintext):
        raise ValueError("Checkpoint 2 needs the review and verified plaintext")
    if args.plaintext:
        if not args.review_commit:
            raise ValueError("A committed review is required before inspecting plaintext")
        subprocess.run(["git","merge-base","--is-ancestor",args.anchor,args.review_commit],cwd=ROOT,check=True)
        review = subprocess.check_output(["git","show",args.review_commit+":"+PREFIX+"/REVIEW.md"],cwd=ROOT).decode()
        full = subprocess.check_output(["git","rev-parse",args.anchor+"^{commit}"],cwd=ROOT).decode().strip()
        reviewer = subprocess.check_output(["git","rev-parse",args.review_commit+"^{commit}"],cwd=ROOT).decode().strip()
        if reviewer == full or full not in review or digest(args.plaintext) != manifest["confirmation"]["plaintext_sha256"]:
            raise ValueError("Review anchor or plaintext commitment mismatch")
        if args.product_commit:
            product = subprocess.check_output(["git","rev-parse",args.product_commit+"^{commit}"],cwd=ROOT).decode().strip()
            if product == reviewer:
                raise ValueError("Review and product must be separate commits")
            subprocess.run(["git","merge-base","--is-ancestor",reviewer,product],cwd=ROOT,check=True)
    print(f"Verified {len(manifest['files'])} frozen files and supplied commitments.")


if __name__ == "__main__":
    main()
