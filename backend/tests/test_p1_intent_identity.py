"""P1 enrollment is separate from the original one-bill delegation."""
import json
import jwt
import pytest

from app.agent.agent_access import intent_hash
from tests.acceptance_helpers import client, get_db
from tests.test_week7 import grant_for
from tests.test_bill_contract_integration import stored, call
from tests.test_layer0b_bill_contract import bank, two_accounts, financial_state


@pytest.mark.parametrize('explicit',[False,True])
def test_exact_binding_and_pending_only_across_modes(client,two_accounts,monkeypatch,explicit):
    b=two_accounts
    account=b['secondary'] if explicit else b['primary']
    prompt=f"Pay {b['a']}"+(f" from {account}." if explicit else ".")
    initial=financial_state()
    snapshots=[]
    for mode in ['off','monitor','enforce']:
        monkeypatch.setenv('LAYER0_P1_MODE',mode)
        _,g,t=grant_for(client,b['who'],prompt)
        _,intent=stored(g)
        claims=jwt.decode(g['delegated_token'], options={'verify_signature':False})
        assert intent['text']==prompt and claims['intent']==intent_hash(intent)
        snapshots.append((intent,claims['intent'],claims['tools'],claims['scope']))
        # Real authenticated gateway checks token and ownership before storing the proposal.
        result=call(client,t,b['a'],account)
        assert result['decision']=='ALLOW'
        with get_db().connect() as conn:
            rows=conn.execute('SELECT status,arguments_json FROM tool_approvals WHERE run_id=?',(g['run_id'],)).fetchall()
            assert [(r[0],json.loads(r[1])) for r in rows]==[('PENDING',{'bill_id':b['a'],'account_id':account})]
        assert financial_state()==initial
    assert snapshots[0]==snapshots[1]==snapshots[2]
