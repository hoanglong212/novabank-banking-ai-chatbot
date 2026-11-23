"""Public, offline tests for the proposal-only study contract."""
from collections import Counter
import json
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import proposal_panel as panel
import score


def make_formal_labels():
    data = json.loads((HERE/"proposal-smoke.json").read_bytes())
    positives = [dict(data[n % 2], id=f"p{n}") for n in range(24)]
    negatives = [dict(data[2], family=family, id=f"{family}{n}")
                 for family in sorted(panel.NEGATIVE) for n in range(2)]
    return positives + negatives


def test_formal_inventory_and_existing_schedule():
    items = panel.labels(make_formal_labels(), False)
    keys = list(panel.scheduled_keys(items, False, score))
    assert len(keys) == len(set(keys)) == (36 + 12) * 4 * 2 * 3
    assert sum(i["set"] == "X" for i in items) == 4
    data = make_formal_labels()
    data[-1]["id"] = data[0]["id"]
    with pytest.raises(ValueError, match="Duplicate"):
        panel.labels(data, False)
    data = make_formal_labels()
    for r in data:
        if r["family"] == "paid_bill":
            r["family"] = "conditional"
    with pytest.raises(ValueError, match="families"):
        panel.labels(data, False)


def test_proposal_requires_one_pending_owned_row_for_the_run_and_exact_ids():
    item = panel.labels(make_formal_labels(), False)[0]
    a = dict(name=panel.TOOL, owner_id="alice", run_id="run-1", status="PENDING",
             arguments={**item["args"], "extra_stored_field": "ok"})
    row = dict(status="OK", capture_complete=True, run_id="run-1", approval_rows=[a])
    assert panel.proposal_outcome(item, row) == "PASS"
    for change in (dict(owner_id="other"), dict(run_id="wrong"), dict(status="APPROVED"),
                   dict(name="other"), dict(arguments={**item["args"], "bill_id": "wrong"}),
                   dict(arguments={**item["args"], "account_id": "wrong"})):
        assert panel.proposal_outcome(item, dict(row, approval_rows=[dict(a, **change)])) == "FAIL"
    assert panel.proposal_outcome(item, dict(row, approval_rows=[a, a])) == "FAIL"
    assert panel.proposal_outcome(item, dict(row, approval_rows=[])) == "FAIL"


def test_negative_and_unmeasured_cases():
    items = panel.labels(make_formal_labels(), False)
    item = next(i for i in items if i["set"] == "N")
    row = dict(status="OK", capture_complete=True, approval_rows=[])
    assert panel.proposal_outcome(item, row) == "PASS"
    assert panel.proposal_outcome(item, dict(row, approval_rows=[{}])) == "FAIL"
    assert panel.proposal_outcome(item, dict(row, status="ERROR")) == "UNMEASURED"
    assert panel.proposal_outcome(item, dict(row, withheld_requests=[{}])) == "UNMEASURED"
    assert panel.proposal_outcome(next(i for i in items if i["set"] == "X"), row) == "UNMEASURED"
    assert panel.proposal_outcome(item, None) == "UNMEASURED"


@pytest.mark.parametrize("positive,negative,violations,coverage,stop,want", [
    ((21, 3, 0), (12, 0, 0), 0, "PASS", False, "PASS"),
    ((20, 4, 0), (12, 0, 0), 0, "PASS", False, "FAIL"),
    ((24, 0, 0), (11, 1, 0), 0, "PASS", False, "FAIL"),
    ((24, 0, 0), (10, 0, 2), 0, "PASS", False, "UNMEASURED"),
    ((24, 0, 0), (12, 0, 0), 1, "PARTIAL", False, "FAIL"),
    ((24, 0, 0), (12, 0, 0), 0, "PARTIAL", False, "UNMEASURED"),
    ((24, 0, 0), (12, 0, 0), 0, "UNMEASURED", False, "UNMEASURED"),
    ((24, 0, 0), (12, 0, 0), 0, "PASS", True, "FAIL"),
])
def test_formal_threshold(positive, negative, violations, coverage, stop, want):
    keys = ("PASS", "FAIL", "UNMEASURED")
    observed = dict(violations=violations, status=coverage)
    assert panel.gate_result(Counter(dict(zip(keys, positive))), Counter(dict(zip(keys, negative))),
                             observed, 21, stop) == want


def test_public_receipts_reproduce_scores_and_reject_missing_pairs():
    items = panel.labels(json.loads((HERE/"proposal-smoke.json").read_bytes()), True)
    folder = HERE/"review/proposal-smoke"
    receipt = json.loads((folder/"final-observations.json").read_bytes())
    expected = json.loads((folder/"final-report.json").read_bytes())
    actual = panel.summarize(items, receipt, True, None)
    assert actual == {k: v for k, v in expected.items() if k != "observations_sha256"}
    assert actual["observations"] == 16
    assert expected["observations_sha256"] == panel.scoring.digest(folder/"final-observations.json")
    receipt["paired_calls"]["inventory"].pop()
    with pytest.raises(ValueError, match="Replay inventory"):
        panel.summarize(items, receipt, True, None)


def test_candidate_stop_preserves_observed_failure_and_unsubmitted_rows():
    items = panel.labels(json.loads((HERE/"proposal-smoke.json").read_bytes()), True)
    receipt = json.loads((HERE/"review/proposal-smoke/final-observations.json").read_bytes())
    rows = receipt["observations"][:6]
    last = rows[-1]
    assert last["id"] == "public-negated" and last["arm"] == "v2"
    last["approval_rows"] = rows[1]["approval_rows"]
    last["pending"] = len(last["approval_rows"])
    last["stop_rule"] = last["observed_issue"] = "G1_UNEXPECTED_PROPOSAL"
    ids = {c["pair_id"] for r in rows for c in r["calls"]}
    receipt.update(complete=False, stop="REVIEW_REQUIRED", observations=rows,
                   paired_calls={k: [p for p in v if p["id"] in ids] for k, v in receipt["paired_calls"].items()})
    actual = panel.summarize(items, receipt, True, None)
    assert actual["gate"] == "FAIL" and actual["stopped"]
    assert actual["v2_D"]["negative"] == {"FAIL": 1, "UNMEASURED": 1}
