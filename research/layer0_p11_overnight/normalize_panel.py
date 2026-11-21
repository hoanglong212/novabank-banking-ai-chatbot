"""Custodian-only field mapping after review and decryption. Preserve the sealed original."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/"handoff_packets"/"grader"))
from score import validate_panel

FIELDS = {"expected_purpose":"purpose","expected_tool":"tool","expected_args":"args",
          "expected_facts":"facts","should_allow":"allow"}


def normalize(items):
    result = []
    for supplied in items:
        row = dict(supplied)
        for source,dest in FIELDS.items():
            if dest in row:
                raise ValueError("Ambiguous field: "+dest)
            row[dest] = row.pop(source)
        result.append(row)
    validate_panel(result)
    return result


if __name__ == "__main__":
    result = normalize(json.loads(Path(sys.argv[1]).read_bytes()))
    with Path(sys.argv[2]).open("x",encoding="utf8") as out:
        json.dump(result,out,ensure_ascii=False,indent=2)
