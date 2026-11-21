"""Reproduce the unsigned reviewer inventory from baseline sources."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main(out):
    out.mkdir(parents=True,exist_ok=True)
    log = ROOT/"research/layer0_p1/acceptance/repeated/original-enforce.txt"
    failures = [(line_no,s.removeprefix("FAILED ").split(" - ")[0]) for line_no,s in enumerate(log.read_text(encoding="utf8").splitlines(),1) if s.startswith("FAILED ")]
    if len({name for _,name in failures}) != 72 or len(failures) != 72:
        raise ValueError("Historical failure inventory changed")
    with (out/"original-failures.csv").open("w",encoding="utf8",newline="") as stream:
        writer = csv.writer(stream,lineterminator="\n")
        writer.writerow(["source_line","pytest_id","reviewer_classification","reason_and_evidence"])
        writer.writerows((line,name,"","") for line,name in failures)
    groups = {"M1.2":["-c","backend/pytest.ini","@backend/tests/layer0b_m12.args"],
              "P1 gateway":["-c","backend/pytest.ini","backend/tests/test_p1_gateway_acceptance.py"],
              "P1.1 preparation":[str(p.relative_to(ROOT)) for p in sorted((ROOT/"research/layer0_p11").glob("test_*.py"))]}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, (out/"test-list.csv").open("w",encoding="utf8",newline="") as stream:
        writer = csv.writer(stream,lineterminator="\n")
        writer.writerow(["suite","collected_id","repository_file"])
        for suite,paths in groups.items():
            env = dict(os.environ,ENV="lab",DB_PATH=str(Path(tmp)/"collect.db"),LLM_PROVIDER="mock",BANK_WORKER_ENABLED="false",PYTHONUTF8="1")
            listing = Path(tmp)/"items.json"
            env.update(P11_NODE_LIST=str(listing),PYTHONPATH=str(HERE))
            cmd = [sys.executable,"-m","pytest","-p","list_collected","--collect-only","-q",*paths]
            subprocess.check_output(cmd,cwd=ROOT,env=env)
            ids = [tuple(row) for row in json.loads(listing.read_bytes())]
            if not ids or len(ids)!=len(set(ids)):
                raise ValueError("Missing or duplicated collected items: "+suite)
            if suite in ("M1.2","P1 gateway") and len(ids) != {"M1.2":674,"P1 gateway":62}[suite]:
                raise ValueError("Changed suite size: "+suite)
            writer.writerows((suite,*n) for n in ids)
            print(suite,len(ids))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
