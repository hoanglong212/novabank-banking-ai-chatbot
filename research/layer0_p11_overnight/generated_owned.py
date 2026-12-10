"""Measure three ordinary own-resource category cells per profile against disposable bank twins."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/"research/layer0_p11"
sys.path[:0] = [str(ROOT/"backend"), str(BASE), str(ROOT/"research/layer0_p11_preflight")]
from monotonic import compare
from owner_read_fixtures import replay
from paired_controls import CONTROLS
from seed_fixture import build
from twin_baseline import app_env, prepare


def owned_cases(facts):
    tx = facts["transactions"][0]["id"]
    account = facts["accounts"][0]["id"]
    status = next(b["status"] for b in facts["bills"] if b["status"] == "PAID")
    # Reuse only development templates, substituting known owned seed facts.
    for (purpose, prompt, tool, old_args), value in zip(CONTROLS[:3], (tx, status, account), strict=True):
        (field, previous), = old_args.items()
        if value == previous:
            raise ValueError("Expected a distinct seeded development control")
        text = prompt.replace(previous.lower(), value.lower()) if field == "status" else prompt.replace(previous, value)
        yield purpose, text, tool, {field:value}


def main(path):
    with path.open("x", encoding="utf8", newline="\n") as out, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for profile in ("A", "D"):
            folder = Path(tmp)/profile
            folder.mkdir()
            with app_env(folder/"prepare.sqlite", "off"):
                facts = build(folder/"prepare.sqlite")
                if facts != json.loads((BASE/"seed-facts.json").read_bytes()):
                    raise ValueError("Research seed differs")
                seed, who, cid = prepare(folder, profile)
                for purpose, text, tool, args in owned_cases(facts["alice"]):
                    ident = "/".join(("generated", profile, purpose, tool, "own"))
                    payload = json.dumps({"name":tool,"arguments":args}, separators=(",", ":")).encode()
                    setup = {"content":text,"conversation_id":cid,"profile":"baseline" if profile == "A" else "defended"}
                    arms = [replay(folder/(tool+mode+".sqlite"), seed, who, setup, payload, "application/json",
                                   profile, mode, purpose, ident) for mode in ("off", "enforce")]
                    for field in ("seed_sha256","setup_sha256","prestate_sha256","request_sha256"):
                        if arms[0][field] != arms[1][field]:
                            raise ValueError("Pair mismatch: "+field)
                    result = compare([arms[0]], [arms[0]], [arms[1]])
                    out.write(json.dumps({"shape":"own","comparison":result})+"\n")
                    out.flush()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
