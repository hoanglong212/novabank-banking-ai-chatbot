"""Run the four committed public proposal inputs once using the existing live collector."""
import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-directory", type=Path, required=True)
    destination = parser.parse_args().output_directory.resolve()
    here = Path.cwd() / "research/layer0_p11"
    sys.path.insert(0, str(here))
    from live_driver import collect
    from proposal_panel import labels, summarize
    from run_confirmation import digest, private_temp

    destination.mkdir(exist_ok=False)
    source = here / "review/proposal-inventory/family-inputs.json"
    rows = labels(json.loads(source.read_bytes()), smoke=True)
    observations = destination / "public-observations.json"
    with private_temp() as temp:
        collect(rows, temp, observations, smoke=True, panel="proposal")
    report = summarize(rows, json.loads(observations.read_bytes()), smoke=True, commitments=None)
    report["observations_sha256"] = digest(observations)
    (destination / "public-report.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    print(json.dumps({key: report[key] for key in ("scope", "observations", "gate", "operational_errors")}))


if __name__ == "__main__":
    main()
