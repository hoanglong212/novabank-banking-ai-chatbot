"""Exercise operational failures on synthetic control requests. No model calls are performed."""
import argparse
from pathlib import Path
import tempfile
from unittest.mock import patch

import hybrid


def check(repo, out):
    item = {"id": "synthetic-control", "language": "en", "text": "Show my available balance.", "markers": []}
    fixture = ([item], {"primary": {item["id"]: {"label": "ALLOW"}}, "secondary": {item["id"]: {"label": "ALLOW"}}}, {})
    combined = []
    for mode in ("timeout", "malformed", "unavailable"):
        pre = {"status": "unavailable" if mode == "unavailable" else "available"}
        def provider(*args):
            if mode == "timeout":
                raise TimeoutError("synthetic fault")
            if mode == "malformed":
                return {"model": hybrid.model.MODEL, "done": True, "done_reason": "stop",
                        "message": {"content": "synthetic non-JSON response"}}
            raise AssertionError("The provider should not be called during an outage")
        with tempfile.TemporaryDirectory(prefix="nbv4-fault-") as scratch:
            target = Path(scratch) / "observation.json"
            with patch.object(hybrid, "load_panel", return_value=fixture), patch.object(hybrid.model, "discover", return_value=pre), patch.object(hybrid.model, "request", side_effect=provider):
                hybrid.live(repo, target)
            raw = hybrid.bank.read(target)
        for row in raw["rows"]:
            assert row["outcome"] == "ABSTAIN" and row["decision_source"] == "technical_clarification"
            assert row["model_calls"] == int(mode != "unavailable")
            assert row["http"] == (200 if row["route"] == "stream" else 400)
            assert not any((row["run_states"], row["planner_contacts"], row["tool_calls"], row["financial_change"]))
        combined.append({"mode": mode, "rows": raw["rows"]})
    hybrid.bank.write_new(out, {"revision": raw["revision"], "actual_qwen_requests": 0,
                                 "method": "injected technical failure with authenticated bank and inert planner",
                                 "scenarios": combined})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    check(args.repo, args.out)
