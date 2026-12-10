"""Export categories and historical reference fingerprints; these files contain no replay decisions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from inventory import expected_cells, historical


def export(folder, previous):
    with (folder/"coverage-plan.jsonl").open("x",encoding="utf8",newline="\n") as output:
        for profile,purpose,tool,shape in sorted(expected_cells()):
            row = dict(profile=profile,purpose=purpose,tool=tool,shape=shape,kind="planned_category")
            output.write(json.dumps(row,sort_keys=True)+"\n")
    with (folder/"p1-references.jsonl").open("x",encoding="utf8",newline="\n") as output:
        for old in historical(previous):
            msg = json.dumps({"name":old["tool"],"arguments":old["arguments"]},sort_keys=True,separators=(",",":"))
            row = {k:old[k] for k in ("id","profile","tool")}
            row.update(kind="historical_input_reference",request_sha256=sha256(msg.encode()).hexdigest())
            output.write(json.dumps(row,sort_keys=True)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("previous_results",type=Path)
    args = parser.parse_args()
    export(args.folder,args.previous_results)
