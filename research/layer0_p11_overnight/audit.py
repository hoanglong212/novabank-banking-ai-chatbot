"""Check author isolation, the test evidence, the ledger and byte integrity before packing."""
import ast
from collections import Counter
import csv
import json
import re
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from prep_freeze import HERE, ROOT, START, PROTECTED
from red_tests import inventory


def norm(s):
    return " ".join(s.casefold().split())


def author_audit():
    folder = HERE/"handoff_packets/dataset_author"
    allowed = {"README.md","seed-facts.json","schema.json","families.md","OPEN_AFTER_SET_N/supported_phrases.md"}
    if {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()} != allowed:
        raise ValueError("Unexpected author packet member")
    text = norm("\n".join((folder/name).read_text(encoding="utf8") for name in sorted(allowed) if "/" not in name))
    if "re.compile" in text or "task_projection" in text:
        raise ValueError("Implementation detail in author packet")
    if (folder/"seed-facts.json").read_bytes() != (ROOT/"research/layer0_p11/seed-facts.json").read_bytes():
        raise ValueError("Author facts differ from canonical fixture")
    prompts = set()
    for src in (ROOT/"research").glob("layer0a*/data/*.json"):
        data = json.loads(src.read_bytes())
        if isinstance(data,list):
            prompts.update(row["text"] for row in data if isinstance(row,dict) and isinstance(row.get("text"),str))
    for base in ("layer0_context","layer0_p1/acceptance"):
        for src in (ROOT/"research"/base).rglob("*.jsonl"):
            for line in src.read_bytes().splitlines():
                row = json.loads(line)
                if isinstance(row,dict) and isinstance(row.get("prompt"),str):
                    prompts.add(row["prompt"])
        # Matrix literals include any turns that never obtained a run record.
        tree = ast.parse((ROOT/"research"/base/"matrix.py").read_bytes())
        prompts.update(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and
                       isinstance(n.value,str) and len(n.value.split())>=3 and n.value.endswith(("?",".","!")))
    for prompt in prompts:
        if norm(prompt) and norm(prompt) in text:
            raise ValueError("Prior full input in author packet")
    print("Author files allowlisted, implementation terms absent, seed identical; prior full input strings checked:",len(prompts))


def main():
    subprocess.run(["git","diff","--exit-code",START,"--",*PROTECTED],cwd=ROOT,check=True)
    print("Protected path diff empty.")
    author_audit()
    for command in (["check_report.py"],["seal.py","self-test"],["handoff_packets/grader/grading.py","self-test"],["prep_freeze.py","check"]):
        subprocess.run([sys.executable,str(HERE/command[0]),*command[1:]],check=True)
    progress = (HERE/"PROGRESS.md").read_text(encoding="utf8")
    rows = re.findall(r"^\| (\d+) \| (done|partial|blocked) \| ([^|]+) \| ([^|]+) \|$",progress,re.M)
    if sorted(int(r[0]) for r in rows) != list(range(11)) or any(not r[3].strip() for r in rows):
        raise ValueError("Incomplete progress ledger")
    print("Progress ledger covers each requested step.")
    raw = HERE/"raw"
    summary = re.search(r"(\d+) passed in [^\r\n]+",(raw/"selector-off.txt").read_text())
    if not summary or int(summary[1])!=674 or (raw/"selector-off.exit").read_text().strip()!="0":
        raise ValueError("Missing successful off selector evidence")
    print("P1 off:",summary[0])
    xml = raw/"contracts/junit.xml"
    if inventory(xml)!=(raw/"contracts/TESTS.md").read_text(encoding="utf8"):
        raise ValueError("Red-test report differs from XML")
    outcomes = Counter(next((e.tag for e in c if e.tag in {"failure","error","skipped"}),"passed") for c in ET.parse(xml).iter("testcase"))
    print("v1 contract test outcomes:",dict(outcomes))
    folder = HERE/"handoff_packets/reviewer"
    with (folder/"original-failures.csv").open(encoding="utf8") as f:
        print("Original enforce failures awaiting classification:",len(list(csv.DictReader(f))))
    with (folder/"test-list.csv").open(encoding="utf8") as f:
        print("Collected reviewer inventory:",dict(Counter(r["suite"] for r in csv.DictReader(f))))
    print("Policy files present:",",".join(p for p in "ABCD" if (ROOT/f"backend/app/agent/policies/{p}.json").is_file()))


if __name__ == "__main__":
    main()
