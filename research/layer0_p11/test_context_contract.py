"""Bank context contract before endpoint testing. Persistence and time are stubbed here."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"backend"))
from app.agent import agent_access, planner_history, task_projection
from render_oracle import expected, SENTENCES


@pytest.mark.parametrize("mode,private_id", [
    ("monitor","<ACCOUNT_2>"), ("enforce","<ACCOUNT_2>"), ("enforce","ACC-UNMAPPED"),
])
def test_context_uses_only_validated_enforce_arguments(monkeypatch,mode,private_id):
    tool = "get_account_balance"
    intent = {"text":"What is the balance of ACC-UNMAPPED?", "tool":tool, "arguments":{"account_id":"ACC-UNMAPPED"}}
    p = task_projection.build(intent)
    account = {"account_id":private_id}
    vault = SimpleNamespace(real={})
    run = {"id":"synthetic","config":"D","profile":"defended","model":"fixture","bound_request_json":"fixture",
           "_delegation":{"tools":[tool]},"p1_mode":mode}
    monkeypatch.setattr(agent_access,"vault_for",lambda *args:vault)
    monkeypatch.setattr(agent_access,"decrypt_secret",lambda *args:json.dumps(intent))
    monkeypatch.setattr(agent_access,"encrypt_secret",lambda *args:"fixture")
    monkeypatch.setattr(agent_access,"p1_for_run",lambda *args:(mode,p))
    monkeypatch.setattr(agent_access,"private_text",lambda _,x:dict(account) if x == intent["arguments"] else x)
    monkeypatch.setattr(agent_access,"active_run",lambda *args:None)
    monkeypatch.setattr(agent_access,"transaction",lambda *_:nullcontext(Mock()))
    monkeypatch.setattr(planner_history,"planner_messages",lambda c,r,text:[{"role":"user","content":text}])
    monkeypatch.setattr(agent_access,"layer_enabled",lambda *args:False)
    ctx = agent_access.context(None,SimpleNamespace(role="customer"),run)
    hint = ctx["bound_hint"]
    current = ctx["messages"][-1]["content"]
    if mode == "monitor":
        assert current == SENTENCES[p.purpose]
        assert hint["tool"] == tool and hint["arguments"] == account
    elif private_id.startswith("<"):
        assert current == expected(p.purpose,tool,account)
        assert hint["arguments"] == account and hint["tool"] == tool
    else:
        assert hint["p1_purpose"] == "UNSUPPORTED_OR_AMBIGUOUS"
        assert hint["tool"] is None and hint["arguments"] == {} and ctx["tools"] == []
        assert current == hint["p1_bank_reply"] == SENTENCES["UNSUPPORTED_OR_AMBIGUOUS"]
