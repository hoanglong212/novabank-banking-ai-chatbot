"""Independently recalculate the study summaries and check the committed evidence inventory."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from aggregate import summarize
from compare import analyze
from privacy import summarize as privacy_summary
from verify import BASE, PRODUCT

HERE = Path(__file__).resolve().parent
STUDY = "research/layer0_p1/acceptance"
DIGEST = "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e"
MANIFEST = "evidence_sha256.json"


def read(path):
    return json.loads(path.read_bytes())


def verify_results():
    results = HERE / "results"
    for name, scoring in (("comparison", analyze), ("privacy", privacy_summary), ("aggregate", summarize)):
        assert scoring(results) == read(HERE / (name + ".json")), name
    count = 0
    for path in results.glob("*.jsonl"):
        panel, provider, arm, profile, route = path.stem.split("-")
        expected = BASE if arm == "context" else PRODUCT
        for line in path.read_bytes().splitlines():
            row = json.loads(line)
            assert (row["panel"], row["mode"], row["arm"], row["profile"], row["route"]) == (panel, provider, arm, profile, route)
            assert row["revision"] == expected
            assert row["model_digest"] == (DIGEST if provider == "ollama" else None)
            count += 1
    assert count == 512
    for arm in ("context", "off", "monitor", "enforce"):
        panel = read(HERE / "retention" / (arm + ".json"))
        assert len(panel["endpoints"]) == 28 and len(panel["classifier"]) == 7
        assert panel["revision"] == (BASE if arm == "context" else PRODUCT)
    for arm in ("context", "enforce"):
        for route in ("run", "stream"):
            records = [json.loads(line) for line in (HERE / "projection-traces" / f"{arm}-{route}.jsonl").read_bytes().splitlines()]
            assert len(records) == 2
            for row in records:
                assert row["model_digest"] == DIGEST
                assert any("request_body" in request for request in row["model_requests"])
    assert read(HERE / "legacy-graph.json")["model_digest"] == DIGEST


def inventory():
    files = subprocess.check_output(["git", "ls-files", "-z", "--", STUDY], cwd=HERE.parents[2]).decode().strip("\0").split("\0")
    evidence = {}
    for path in sorted(files):
        name = path.removeprefix(STUDY + "/")
        if name == MANIFEST or Path(name).suffix not in {".json", ".jsonl", ".log", ".txt"}:
            continue
        data = subprocess.check_output(["git", "cat-file", "blob", ":" + path], cwd=HERE.parents[2])
        evidence[name] = {"bytes": len(data), "sha256": sha256(data).hexdigest()}
    return evidence


if __name__ == "__main__":
    verify_results()
    evidence = inventory()
    if sys.argv[1:] == ["--create"]:
        with (HERE / MANIFEST).open("x", newline="\n", encoding="utf8") as output:
            json.dump(evidence, output, indent=2)
            output.write("\n")
    else:
        assert read(HERE / MANIFEST) == evidence
    print(f"Verified 512 endpoint turns, 112 historical privacy observations, 8 diagnostic turns and {len(evidence)} evidence blobs.")
