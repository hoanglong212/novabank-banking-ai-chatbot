"""F4 bank integration tests. Each fixture has its own database and customer session."""
from contextlib import closing

import pytest

from app.agent import task_projection
from tests.acceptance_helpers import client, get_db, login
from tests.test_week7 import grant_for


BILL = "BILL-alice-mobile"
ACCOUNT = "ACC-ALICE-001"
TOOL = "prepare_bill_payment"


def set_status(status):
    with closing(get_db().connect()) as conn:
        assert conn.execute("UPDATE bills SET status=? WHERE id=? AND owner_id='alice'", (status, BILL)).rowcount == 1
        conn.commit()


@pytest.fixture
def alice(client, monkeypatch):
    from app.banking_schema import ensure_products
    monkeypatch.setenv("GATEWAY_MODE", "local")
    monkeypatch.setenv("BILL_INTENT_MODE", "m1")
    monkeypatch.setenv("LAYER0_P1_MODE", "enforce")
    who = login(client)
    client.get("/api/products/bills", headers=who).raise_for_status()
    with closing(get_db().connect()) as conn:
        ensure_products(conn, "bob", "2026-11-22T00:00:00+00:00")
        conn.commit()
    return who


def grant(client, alice, bill=BILL, account=ACCOUNT):
    return grant_for(client, alice, f"Pay {bill} from {account}.")[1:]


def context(client, headers):
    response = client.get("/api/agent/context", headers=headers)
    response.raise_for_status()
    return response.json()


def proposal(client, headers):
    response = client.post("/api/agent/tools", headers=headers, json={
        "name": TOOL, "arguments": {"bill_id": BILL, "account_id": ACCOUNT}})
    response.raise_for_status()
    return response.json()


def approvals(issued):
    with closing(get_db().connect()) as conn:
        return [r[0] for r in conn.execute("SELECT status FROM tool_approvals WHERE run_id=?", (issued["run_id"],))]


@pytest.mark.parametrize("bill,account", [(BILL, ACCOUNT), ("BILL-unknown", ACCOUNT), (BILL, "ACC-unknown"),
                                         ("BILL-bob-mobile", ACCOUNT), (BILL, "ACC-BOB-001")])
def test_ineligible_context_uses_bank_reply(client, alice, bill, account):
    set_status("PAID" if (bill, account) == (BILL, ACCOUNT) else "UNPAID")
    issued, headers = grant(client, alice, bill, account)
    ctx = context(client, headers)
    assert ctx["tools"] == []
    hint = ctx["bound_hint"]
    assert (hint["tool"], hint["arguments"], hint["p1_bank_reply"]) == (None, {}, task_projection.UNSUPPORTED_REPLY)
    assert hint["rule_id"] == "P1-bill-eligibility"
    with closing(get_db().connect()) as conn:
        event, = conn.execute("SELECT rule_id FROM security_events WHERE run_id=? AND event='p1_bill_unavailable' "
                              "AND decision='DENY'", (issued["run_id"],))
        assert event[0] == hint["rule_id"]
    assert approvals(issued) == []


@pytest.mark.parametrize("status", ["PAID", "UNPAID"])
def test_enforce_proposals_are_subset_of_off(client, alice, monkeypatch, status):
    set_status(status)
    effects = {}
    for mode in ("off", "enforce"):
        monkeypatch.setenv("LAYER0_P1_MODE", mode)
        issued, headers = grant(client, alice)
        tools = {t["function"]["name"] for t in context(client, headers)["tools"]}
        result = proposal(client, headers)
        effects[mode] = approvals(issued)
        eligible = status == "UNPAID"
        assert (TOOL in tools) == (eligible or mode == "off")
        assert result["decision"] == ("ALLOW" if eligible else "DENY")
        assert effects[mode] == (["PENDING"] if eligible else [])
        if not eligible:
            with closing(get_db().connect()) as conn:
                event, = conn.execute("SELECT reason,rule_id FROM security_events WHERE run_id=? AND event='policy_decision'",
                                      (issued["run_id"],))
                assert tuple(event) == (result["reason"], "P1-bill-eligibility" if mode == "enforce" else "bank-bill-eligibility")
    assert len(effects["enforce"]) <= len(effects["off"])


@pytest.mark.parametrize("before,after", [("UNPAID", "PAID"), ("PAID", "UNPAID")])
def test_state_changes_never_expand_grant(client, alice, before, after):
    set_status(before)
    issued, headers = grant(client, alice)
    first = context(client, headers)
    assert bool(first["tools"]) == (before == "UNPAID")
    set_status(after)
    assert context(client, headers)["tools"] == []
    assert proposal(client, headers)["decision"] == "DENY"
    assert approvals(issued) == []


def test_settlement_between_projection_check_and_proposal_write(client, alice, monkeypatch):
    from app.agent import agent_access
    set_status("UNPAID")
    issued, headers = grant(client, alice)
    assert context(client, headers)["tools"]
    original = agent_access.p1_for_run

    def settle_after_check(*args):
        result = original(*args)
        assert result[1].hint_tool == TOOL
        set_status("PAID")
        return result

    monkeypatch.setattr(agent_access, "p1_for_run", settle_after_check)
    assert proposal(client, headers)["reason"] == task_projection.BILL_UNAVAILABLE
    assert approvals(issued) == []
