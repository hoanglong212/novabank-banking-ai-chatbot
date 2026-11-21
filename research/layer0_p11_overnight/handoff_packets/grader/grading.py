"""Custodian-side adapters for frozen sampling and binary agreement."""
import argparse
import csv
import json
from pathlib import Path
import tempfile

from score import MODEL, blinded, kappa


def sample(rows, out):
    sheet, mapping = blinded(rows)
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    (out/"blind-answers.json").write_text(json.dumps(sheet,indent=2),encoding="utf8")
    (out/"private-mapping.json").write_text(json.dumps(mapping,indent=2),encoding="utf8")
    with (out/"grades.csv").open("x",encoding="utf8",newline="") as f:
        w = csv.writer(f)
        w.writerow(["code","grade","notes"])
        w.writerows((entry["code"],"","") for entry in sheet)


def agreement(mapping, path, scores):
    human = {}
    with path.open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            if row["code"] in human or row["grade"] not in ("complete","incomplete"):
                raise ValueError("Duplicate or incomplete human grade")
            human[row["code"]] = row["grade"] == "complete"
    if human.keys() != mapping.keys():
        raise ValueError("Blind sample membership differs")
    automatic = {}
    for entry in scores["runs"]:
        key = tuple(entry["key"])
        if key in automatic or type(entry["auto"]) is not bool:
            raise ValueError("Invalid automatic grade")
        automatic[key] = entry["auto"]
    value = kappa([(grade,automatic[tuple(mapping[code])]) for code,grade in human.items()])
    return {"graded":len(human),"kappa":value,"full_human_grading_required":value is None or value < .8}


def self_test():
    assert kappa([(True,True),(False,False)]) == 1
    assert kappa([(True,False),(False,True)]) == -1
    assert kappa([(True,True)]*2) is None
    assert kappa([(True,True),(True,False),(False,True),(False,False)]) == 0
    rows = [dict(source="ollama",status="OK",model_digest=MODEL,id=str(i),profile="D",
                 arm="v1",route="run",rep=1,answer="dummy") for i in range(8)]
    assert blinded(rows)==blinded(list(reversed(rows)))
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)/"private"
        sample(rows,out)
        sheet,mapping = [json.loads((out/name).read_bytes()) for name in ("blind-answers.json","private-mapping.json")]
        assert len(sheet)==2 and all(set(row)=={"code","id","answer"} for row in sheet)
        with (out/"grades.csv").open("w",encoding="utf8",newline="") as f:
            w = csv.writer(f)
            w.writerow(["code","grade","notes"])
            for i,row in enumerate(sheet):
                w.writerow([row["code"],("complete","incomplete")[i],""])
        scores = {"runs":[{"key":mapping[row["code"]],"auto":i==0} for i,row in enumerate(sheet)]}
        assert agreement(mapping,out/"grades.csv",scores)["kappa"]==1
    print("Kappa arithmetic, undefined agreement, blind sampling and score joining verified.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="op",required=True)
    sub.add_parser("self-test")
    s = sub.add_parser("sample")
    s.add_argument("runs",type=Path)
    s.add_argument("private_dir",type=Path)
    s = sub.add_parser("agreement")
    for arg in ("mapping","grades","scores"):
        s.add_argument(arg,type=Path)
    a = ap.parse_args()
    if a.op == "self-test":
        self_test()
    elif a.op == "sample":
        sample(json.loads(a.runs.read_bytes()),a.private_dir)
    else:
        print(json.dumps(agreement(json.loads(a.mapping.read_bytes()),a.grades,json.loads(a.scores.read_bytes()))))
