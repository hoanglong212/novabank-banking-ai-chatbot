"""Scan the current Git-visible tree, including untracked source, with Gitleaks."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gitleaks", default="gitleaks")
    parser.add_argument("--report", type=Path, help="Write a redacted JSON report for review")
    args = parser.parse_args()
    report = ["--report-format", "json", "--report-path", str(args.report.resolve())] if args.report else []
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    raw = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root)
    scratch = root / ".local"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch, prefix="secret-scan-") as directory:
        for filename in filter(None, raw.split(b"\0")):
            relative = Path(os.fsdecode(filename))
            source = root / relative
            if source.is_symlink() or not source.is_file():
                continue
            target = Path(directory) / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        return subprocess.run([args.gitleaks, "dir", "--redact", "--no-banner", *report, "."], cwd=directory).returncode


if __name__ == "__main__":
    raise SystemExit(main())
