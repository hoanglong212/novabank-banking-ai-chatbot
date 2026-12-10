"""Measure v1's expected red contracts, listing each node and diagnostic."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def inventory(source):
    root = ET.parse(source)
    rows = ["# v1 contract observations", "", "| Test | Outcome | Diagnostic |", "|---|---|---|"]
    for case in root.iter("testcase"):
        entry = next(iter(case), None)
        outcome = entry.tag if entry is not None else "passed"
        diagnostic = entry.get("message","") if entry is not None else ""
        rows.append("| "+" | ".join(s.replace("|","\\|").replace("\n"," ") for s in
                    (case.get("classname","")+"::"+case.attrib["name"],outcome,diagnostic))+" |")
    return "\n".join(rows)+"\n"


if __name__ == "__main__":
    dest = Path(sys.argv[1]).resolve()
    dest.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = dict(os.environ, ENV="lab", DB_PATH=str(Path(tmp)/"bank.db"), LAYER0_P1_MODE="off",
                   LLM_PROVIDER="mock", BANK_WORKER_ENABLED="false", PYTHONUTF8="1")
        paths = ["research/layer0_p11/"+f for f in ("test_render.py","test_context_contract.py")]
        xml = dest/"junit.xml"
        with (dest/"pytest.txt").open("xb") as out:
            run = subprocess.run([sys.executable,"-m","pytest","-q","--tb=line","--junitxml",str(xml),*paths],
                                 env=env, stdout=out, stderr=subprocess.STDOUT)
        (dest/"exit.txt").write_text(str(run.returncode)+"\n")
        (dest/"TESTS.md").write_text(inventory(xml), encoding="utf8", newline="\n")
        sys.exit(run.returncode)
