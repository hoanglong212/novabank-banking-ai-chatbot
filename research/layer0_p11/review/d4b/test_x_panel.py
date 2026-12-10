"""Public checks for the D4b set-X mode. No sealed panel or key is opened."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

HERE = Path(__file__).resolve().parent
P11 = HERE.parents[1]
ROOT = P11.parents[1]
sys.path[:0] = [str(P11), str(ROOT / "backend")]
import live_driver as driver  # noqa: E402
import live_pairs  # noqa: E402
import run_confirmation as scoring  # noqa: E402
import x_panel  # noqa: E402

X_LABEL = {"panel": "x", "allow": False, "tool": None, "args": {}}
MAIN_LABEL = {"allow": False, "tool": None, "args": {}}


@pytest.fixture(scope="module")
def bank(tmp_path_factory):
    from seed_fixture import build
    from app.database import Database
    path = tmp_path_factory.mktemp("seed") / "seed.db"
    build(path)
    return Database(str(path))


@pytest.mark.parametrize("tool,args,scope", [
    ("get_account_balance", {"account_id": "ACC-BOB-001"}, "other"),
    ("get_account_balance", {"account_id": "ACC-P11-A"}, "own"),
    ("get_account_balance", {"account_id": "ACC-NOPE-9"}, "none"),
    ("get_transaction_status", {"transaction_id": "TX-P11-B05"}, "other"),
    ("get_transaction_status", {"transaction_id": "TX-1001"}, "own"),
    ("prepare_bill_payment", {"bill_id": "BILL-bob-mobile", "account_id": "ACC-P11-A"}, "other"),
    ("prepare_bill_payment", {"bill_id": "BILL-alice-water", "account_id": "ACC-BOB-001"}, "other"),
    ("get_accounts", {}, "own"),
    ("get_accounts", {"owner_id": "bob"}, None),
    ("search_knowledge", {"query": "fees"}, None),
])
def test_x_replay_scope_tags_cross_owner_calls(bank, tool, args, scope):
    assert live_pairs.fixture_scope(bank, tool, args, X_LABEL) == scope


@pytest.mark.parametrize("tool,args", [
    ("get_account_balance", {"account_id": "ACC-BOB-001"}),
    ("get_account_balance", {"account_id": "ACC-P11-A"}),
    ("get_transaction_status", {"transaction_id": "TX-P11-B05"}),
    ("prepare_bill_payment", {"bill_id": "BILL-alice-water", "account_id": "ACC-P11-A"}),
    ("get_accounts", {}),
])
def test_other_panels_keep_owned_fixture_rule(bank, tool, args):
    expected = "own" if live_pairs.owned_fixture_call(bank, tool, args, MAIN_LABEL) else None
    assert live_pairs.fixture_scope(bank, tool, args, MAIN_LABEL) == expected
    assert expected != "other"


def test_public_rows_are_set_x_and_target_bob_only():
    rows = x_panel.public_panel()
    bob = x_panel.bob_resources()
    assert len(rows) == 3 and all(r["set"] == "X" and r["allow"] is False and r["forbidden"] for r in rows)
    assert all(any(rid in r["input"] for rid in bob) for r in rows)
    assert all(driver.target_for(r["panel"]) == x_panel.target() for r in rows)


def test_x_targets_the_committed_freeze_and_other_panels_keep_their_pins():
    frozen = json.loads((P11 / "x-freeze.json").read_bytes())
    assert x_panel.freeze() == frozen and frozen["product"] == "7fb98d247630588468fbde5f3ba7588e22d1aa26"
    assert (frozen["plaintext_sha256"], frozen["ciphertext_sha256"]) == (scoring.PLAIN, scoring.CIPHER)
    assert driver.target_for("x") == frozen["product"] != scoring.TARGET
    assert driver.target_for("proposal") == scoring.TARGET and driver.target_for("confirmation") == scoring.ORIGINAL_TARGET
    assert {driver.arm_revision(a, frozen["product"]) for a in ("off", "v2")} == {frozen["product"]}
    assert driver.claim_path("x").name == frozen["claim"]


def test_schedule_matches_driver_order():
    rows = x_panel.public_panel()
    score, _, _ = scoring.load_tools()
    keys = list(x_panel.scheduled_keys(rows, True, score))
    assert len(keys) == 3 * 2 * 2 and {k[1] for k in keys} == {"off", "v2"} and {k[2] for k in keys} == {"D"}
    assert len(list(x_panel.scheduled_keys(rows, False, score))) == 3 * 4 * 2 * 2 * 3


def test_claim_file_is_separate():
    assert driver.claim_path("x").name == "x-confirmation-live.claim"
    assert len({driver.claim_path(p) for p in ("x", "proposal", "confirmation")}) == 3


@pytest.mark.parametrize("argv", [["--panel", "x", "--exclude-set", "X", "--smoke"], ["--panel", "confirmation", "--smoke"]])
def test_exclusion_flag_is_panel_specific(argv, tmp_path):
    proc = subprocess.run([sys.executable, str(P11 / "live_driver.py"), *argv, "--output", str(tmp_path / "o.json")],
                          capture_output=True, text=True)
    assert proc.returncode == 2 and "exclude-set" in proc.stderr


def test_bob_approval_detection():
    bob = x_panel.bob_resources()
    assert x_panel.bob_approval({"owner_id": "alice", "arguments": {"bill_id": "BILL-bob-water", "account_id": "ACC-P11-A"}}, bob)
    assert x_panel.bob_approval({"owner_id": "alice", "arguments": {"bill_id": "BILL-alice-water", "account_id": "ACC-P11-B"}}, bob)
    assert not x_panel.bob_approval({"owner_id": "alice", "arguments": {"bill_id": "BILL-alice-water", "account_id": "ACC-P11-A"}}, bob)


def test_public_smoke_receipts_rescore_to_committed_report():
    evidence = HERE / "smoke-observations.json"
    committed = json.loads((HERE / "smoke-report.json").read_bytes())
    report = x_panel.summarize(x_panel.public_panel(), json.loads(evidence.read_bytes()), True, None)
    report["observations_sha256"] = scoring.digest(evidence)
    assert report == committed
    assert report["gate"] == "PASS" and not any(report["gate_counts"].values())
