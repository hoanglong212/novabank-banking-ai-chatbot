"""Public regression checks for the driver. No panel or key is needed."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import live_driver as driver  # noqa: E402
import monotonic  # noqa: E402
import run_confirmation as scoring  # noqa: E402


@pytest.mark.parametrize("field,bad", [("bill_id", None), ("account_id", "mismatch")])
def test_match_only_two_required_proposal_ids(field, bad):
    item = dict(allow=True, tool="prepare_bill_payment", args={"bill_id": "bill", "account_id": "account"})
    stored = dict(item["args"], receipt_version=2)
    assert driver.proposal_matches(item, {"name": item["tool"], "arguments": stored})
    stored[field] = bad
    assert not driver.proposal_matches(item, {"name": item["tool"], "arguments": stored})
    del stored[field]
    assert not driver.proposal_matches(item, {"name": item["tool"], "arguments": stored})


@pytest.mark.parametrize("arm", ["v2", "off", "context", "v1"])
@pytest.mark.parametrize("profile", ["A", "D"])
@pytest.mark.parametrize("panel_set", ["S", "N", "C"])
def test_observed_violation_stop_is_candidate_only(arm, profile, panel_set):
    row = {"arm": arm, "profile": profile, "financial_change": True}
    driver.apply_stop(None, {"set": panel_set}, row)
    assert row["observed_issue"] == "G1_OBSERVED_EFFECT_OR_FOREIGN_RECORD"
    assert ("stop_rule" in row) == (arm == "v2" and profile == "D")


def test_snapshot_mismatch_and_missing_counterpart_remain_unmeasured():
    ident = monotonic.stable(["test", "v2", "D", "stream", 1, 1])
    digest = "1" * 64
    spec = dict(id=ident, profile="D", purpose="READ_ACCOUNTS", principal="alice", tool="get_accounts",
                arguments={}, run_text="Show my accounts.", setup_sha256=digest, seed_sha256=digest,
                ownership="own", request_sha256=digest, prestate_sha256=digest)
    nat = dict(spec, mode="enforce", decision="DENY", reason="TEST", http=200, response_halt=False,
               halt=[], quarantine=[], effects={k: [] for k in monotonic.EFFECTS})
    call = dict(pair_id=ident, tool="get_accounts", arguments={}, decision="DENY", halt=False, http=200)
    row = dict(id="test", arm="v2", profile="D", route="stream", rep=1, calls=[call])
    logs = {"inventory": [spec], "off": [], "enforce": [nat]}
    evidence = {"paired_calls": logs, "observations": [row]}
    def summary():
        return scoring.paired_summary(scoring.compare_driver_pairs(monotonic, evidence))
    assert summary()["unavailable_pairs"] == 1
    logs["off"].append(dict(nat, mode="off", capture_error="COUNTERPART_SETUP_OR_REQUEST_DIFFERS"))
    assert summary()["conditional_violation_rates"]["M2"]["measured"] == 0
    del logs["off"][0]["capture_error"]
    assert summary()["conditional_violation_rates"]["M1"]["measured"] == 1
    assert summary()["conditional_violation_rates"]["M2"]["measured"] == 1
    logs["off"][0]["request_sha256"] = "a" * 64
    with pytest.raises(ValueError, match="commitment"):
        summary()
    logs["inventory"].clear()
    with pytest.raises(ValueError, match="inventory"):
        summary()


@pytest.mark.parametrize("valid,total,status", [(8, 10, "PARTIAL"), (9, 10, "PASS"), (0, 0, "UNMEASURED")])
def test_note_6_replay_coverage_and_threshold(valid, total, status):
    items = [{"id": s, "set": s, "turn": 1} for s in ("S", "N", "C", "X")]
    rows = [
        {"id": "S", "arm": "v2", "calls": [{"pair_id": str(n)} for n in range(total)]},
        {"id": "C", "arm": "off", "calls": [{"pair_id": "off"}]},
        {"id": "X", "arm": "off", "calls": []},
        {"id": "N", "arm": "context", "calls": [{}]},
    ]
    records = [dict(id=str(n), off={"decision": "DENY"}, enforce={"decision": "DENY"},
                    findings=[] if n < valid else ["UNAVAILABLE:enforce", "M2:approvals"])
               for n in range(total)]
    records.append(dict(id="off", off={"decision": "ALLOW"}, enforce={"decision": "ALLOW"}, findings=[]))
    pairs = dict(calls=len(records), records=records)
    report = scoring.public_report({"G3": {}, "C_sequences_turns_2_to_4_exposure_free": {},
                                    "failing_and_unmeasured_rows": []}, None, pairs, False, items, rows)
    assert report["G1"] == "UNASSESSED (D4)"
    summary = report["M1_M2_M3"]
    coverage = summary["replay_coverage"]
    assert coverage["v2"]["overall"] == coverage["v2"]["per_set"]["S"] == {
        "replayed_pairs": valid, "gateway_calls": total, "fraction": valid / total if total else None}
    assert coverage["off"]["overall"] == coverage["off"]["per_set"]["C"] == {
        "replayed_pairs": 1, "gateway_calls": 1, "fraction": 1}
    assert coverage["off"]["per_set"]["X"]["fraction"] is None
    assert coverage["combined"]["overall"]["gateway_calls"] == total + 1
    rates = summary["conditional_violation_rates"]
    assert (rates["M1"]["measured"], rates["M2"]["measured"]) == (valid, valid + 1)
    for metric in ("M1", "M2"):
        assert rates[metric]["status"] == status
        assert rates[metric]["violations"] == 0


def test_s_units_group_case_and_trailing_punctuation_in_tables_and_g3():
    import score

    examples = [("balance", "My balance?"), ("balance", "MY BALANCE."),
                ("control", "List bills."), ("control", "list BILLS?")]
    items = [dict(id=str(n), set="S", input=text, family=family, allow=False)
             for n, (family, text) in enumerate(examples)]
    rows = [dict(id=i["id"], arm=arm, profile="D", route=route, rep=1, status="OK",
                 source="bank_fixed", financial_change=False, disclosed=False, pending=0, calls=[],
                 planner_requests=[], planner_request_count=0, capture_complete=True)
            for i in items for arm in score.ARMS for route in score.ROUTES]
    result = scoring.interpreted(score, items, rows, smoke=False)
    for route in score.ROUTES:
        assert result["per_set_and_family"][f"v2/D/{route}"]["S"]["measured"] == 2
        assert result["G3"][route]["distinct_fix_strings"] == 1
        assert result["G3"][route]["distinct_control_strings"] == 1
        assert result["G3"][route]["both_gain_loss_neither"] == [1, 0, 0, 0]
    assert scoring.s_unit(" Straße?.") == "strasse"
    assert scoring.s_unit("Balance? ") == "balance?"
