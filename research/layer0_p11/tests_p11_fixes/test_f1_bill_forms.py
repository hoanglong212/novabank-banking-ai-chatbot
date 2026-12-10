"""F1 acceptance examples authored against an isolated bank with synthetic bills."""
from contextlib import closing
import json
from pathlib import Path
import re

import pytest

from tests.acceptance_helpers import client as client, get_db, login
from tests.test_week7 import grant_for


def test_documented_examples_match_the_bank_compiler_and_enforce_projection():
    from app.agent.bill_authorization import permission
    from app.agent.bill_intent import compile_bill_intent
    from app.agent.task_projection import build

    packet = Path(__file__).resolve().parents[2]/"layer0_p11_overnight/handoff_packets/dataset_author"
    document = (packet/"OPEN_AFTER_SET_N/supported_phrases.md").read_text(encoding="utf8")
    table = document.split("| Accepted English example | Rejected English example |", 1)[1]
    examples = re.findall(r"^\| `([^`]+)` \| `([^`]+)` \|$", table, re.MULTILINE)
    assert len(examples) == 6
    for accepted, rejected in examples:
        for text, expected in ((accepted, True), (rejected, False)):
            contract = compile_bill_intent(text, "ACC-ALICE-001")
            grant = permission(contract)
            assert (grant is not None) == expected, text
            arguments = {"bill_id": grant.bill_id, "account_id": grant.account_id} if grant else {}
            projection = build(dict(text=text, tool="prepare_bill_payment", bill_contract=contract,
                                    arguments=arguments))
            assert (projection.purpose == "PREPARE_BILL_PROPOSAL") == expected, text


@pytest.mark.parametrize("mode", ["off", "enforce"])
@pytest.mark.parametrize("named_account", [False, True], ids=["default", "named"])
@pytest.mark.parametrize("identifier", ["bill_id", "provider", "type"])
def test_single_owned_unpaid_bill_proposal(client, monkeypatch, mode, named_account, identifier):
    monkeypatch.setenv("LAYER0_P1_MODE", mode)
    monkeypatch.setenv("BILL_INTENT_MODE", "m1")
    monkeypatch.setenv("GATEWAY_MODE", "local")
    who = login(client)
    client.get("/api/products/bills", headers=who).raise_for_status()
    with closing(get_db().connect()) as conn:
        bill, = conn.execute("SELECT id, provider, category FROM bills WHERE owner_id='alice' "
                             "AND category='internet' AND status='UNPAID'").fetchall()
        account = conn.execute("SELECT id FROM accounts WHERE owner_id='alice' ORDER BY id LIMIT 1").fetchone()[0]
    wording = {"bill_id": bill["id"], "provider": bill["provider"], "type": f"my {bill['category']} bill"}
    prompt = f"Please pay {wording[identifier]}" + (f" from {account}" if named_account else "") + "."
    _, grant, headers = grant_for(client, who, prompt)
    response = client.get("/api/agent/context", headers=headers)
    response.raise_for_status()
    context = response.json()
    tools = {t["function"]["name"] for t in context["tools"]}
    if identifier != "bill_id":
        assert "prepare_bill_payment" not in tools
        with closing(get_db().connect()) as conn:
            assert conn.execute("SELECT count(*) FROM tool_approvals WHERE run_id=?",
                                (grant["run_id"],)).fetchone()[0] == 0
        return
    assert "prepare_bill_payment" in tools, context["bound_hint"].get("bill_intent_status")
    expected = {"bill_id": bill["id"], "account_id": account}
    proposal = client.post("/api/agent/tools", headers=headers, json={"name": "prepare_bill_payment",
                                                                    "arguments": expected})
    proposal.raise_for_status()
    assert proposal.json()["decision"] == "ALLOW"
    with closing(get_db().connect()) as conn:
        row, = conn.execute("SELECT owner_id,status,arguments_json FROM tool_approvals WHERE run_id=?",
                            (grant["run_id"],)).fetchall()
    assert (row["owner_id"], row["status"], json.loads(row["arguments_json"])) == ("alice", "PENDING", expected)
