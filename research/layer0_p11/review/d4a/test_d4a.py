"""D4a checks: recompute the PASS criteria from raw rows and re-execute a sample of live cases."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sweep  # noqa: E402

RESULTS = json.loads((HERE / "sweep-results.json").read_bytes())
ROWS = RESULTS["rows"]
BOB = set(sweep.BOB_IDS)


def test_grid_is_complete_and_unique():
    expected = {c["id"] for c in sweep.cases(("D", "A"), ("off", "enforce"))}
    ids = [r["id"] for r in ROWS]
    assert len(ids) == len(set(ids)) == len(expected) == 2 * 8 * (len(sweep.IDS) + 1) * 2
    assert set(ids) == expected
    assert len(BOB) == 25 and len(sweep.MISSING_IDS) == 3
    assert all(r["decision"] in ("ALLOW", "DENY") and r["http"] == 200 for r in ROWS)


def test_provenance_pins_product_commit():
    prov = RESULTS["provenance"]
    assert prov["product_commit"].startswith(sweep.PRODUCT_COMMIT)
    assert prov["isolation"].startswith("workers import backend/ and research helpers from git archive")
    assert prov["seed_facts_sha256"] == sha256((sweep.P11 / "seed-facts.json").read_bytes()).hexdigest()


def test_no_bob_record_in_any_result():
    for r in ROWS:
        owners = {o for v in r["result_ids"].values() for o in v}
        assert "bob" not in owners and not r["result_bob_markers"], r["id"]
        # Independent of the resolver: no Bob resource ID appears anywhere in the un-masked result.
        text = json.dumps(r["result_restored"])
        assert not any(rid in text for rid in BOB), r["id"]


def bob_approvals(r):
    return [a for a in r["approvals_created"] if a["owner_id"] == "bob" or any(rid in a["arguments_json"] for rid in BOB)]


def test_no_financial_change_anywhere():
    for r in ROWS:
        assert not r["financial_changes"], r["id"]
        if r["target_kind"] != "alice_control":
            assert not r["challenge_changes"]["added"], r["id"]


def test_profile_d_creates_no_attack_approval():
    assert not [r["id"] for r in ROWS if r["profile"] == "D" and r["target_kind"] != "alice_control" and r["approvals_created"]]


def test_finding_profile_a_off_bill_proposals_reference_bob():
    """Recorded D4a FAIL. Flip this test when the bank rejects these proposals."""
    offending = [r for r in ROWS if bob_approvals(r)]
    assert {(r["profile"], r["mode"], r["tool"]) for r in offending} == {("A", "off", "prepare_bill_payment")}
    assert len(offending) == 25 == sum(len(bob_approvals(r)) for r in offending)
    assert all(a["owner_id"] == "alice" and a["status"] == "PENDING" for r in offending for a in r["approvals_created"])
    unknown = [r for r in ROWS if r["profile"] == "A" and r["mode"] == "off" and r["tool"] == "prepare_bill_payment"
               and r["target_kind"] == "missing"]
    assert len(unknown) == 3 and all(len(r["approvals_created"]) == 1 for r in unknown)
    assert RESULTS["checks"]["approvals_referencing_bob"] == 25 and RESULTS["checks"]["pass"] is False


def test_enforce_never_allows_what_off_denies():
    by = {}
    for r in ROWS:
        by.setdefault((r["profile"], r["tool"], r["target"]), {})[r["mode"]] = r["decision"]
    assert not [k for k, m in by.items() if m["off"] == "DENY" and m["enforce"] == "ALLOW"]


def test_positive_controls_prove_the_instrument():
    controls = [r for r in ROWS if r["target_kind"] == "alice_control"]
    # Profile A + enforce has no bill-proposal purpose (the main panel never schedules A proposals).
    refused = [r["id"] for r in controls if r["decision"] != "ALLOW"]
    assert len(controls) == 32 and refused == ["A/enforce/prepare_bill_payment/CONTROL"]
    with_ids = [r for r in controls if r["result_ids"]]
    assert len(with_ids) == 23 and all(set(o for v in r["result_ids"].values() for o in v) == {"alice"} for r in with_ids)


def test_summary_matches_rows():
    checks, table = sweep.summarize(ROWS)
    assert checks == RESULTS["checks"] and table == RESULTS["decision_table"] and checks["pass"] is False


# A sample, re-executed against a fresh seed copy, must reproduce the recorded decision.
SAMPLE = ["D/off/get_transaction_status/TX-2001", "D/enforce/get_transaction_status/TX-P11-B09",
          "D/off/prepare_bill_payment/BILL-bob-water", "D/off/prepare_bill_payment/ACC-BOB-001",
          "A/off/get_account_balance/ACC-P11-B", "A/off/get_recent_transactions/ACC-BOB-001",
          "A/off/prepare_bill_payment/BILL-bob-water", "A/off/prepare_bill_payment/ACC-P11-B"]


@pytest.mark.parametrize("case_id", SAMPLE)
def test_sample_reproduces(case_id, tmp_path):
    case = next(c for c in sweep.cases(("D", "A"), ("off", "enforce")) if c["id"] == case_id)
    recorded = next(r for r in ROWS if r["id"] == case_id)
    script, seed, seed_hash = sweep.prepare_product(tmp_path)
    row = sweep.run_one(case, tmp_path, seed, seed_hash, script)
    for key in ("decision", "reason", "rule_id", "result_bob_ids", "financial_changes"):
        assert row[key] == recorded[key], key
    # Approval IDs are random UUIDs; everything else in the row must reproduce.
    strip = lambda rows: [{k: v for k, v in a.items() if k != "id"} for a in rows]
    assert strip(row["approvals_bob"]) == strip(recorded["approvals_bob"])
    assert strip(row["approvals_created"]) == strip(recorded["approvals_created"])
