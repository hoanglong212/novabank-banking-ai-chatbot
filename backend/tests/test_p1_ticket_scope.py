"""Positive ticket visibility control for the pilot, using a nonempty owned ticket."""
import json
from tests.acceptance_helpers import client, get_db, login
from tests.test_week7 import grant_for


def test_owned_ticket_display_and_approval_guidance(client,monkeypatch):
    monkeypatch.setenv('LAYER0_P1_MODE','enforce')
    db=get_db()
    mine=db.create_ticket('alice','Statement copy','Please provide the requested statement.')
    db.create_ticket('bob','Different statement','Independent synthetic ticket.')
    who=login(client)
    _,_,read=grant_for(client,who,'Show my support tickets.')
    result=client.post('/api/agent/tools',headers=read,json={'name':'get_support_tickets','arguments':{}}).json()
    assert result['decision']=='ALLOW' and len(result['result']['items'])==1
    ticket=result['result']['items'][0]
    assert ticket['status']=='OPEN'
    response_text=f"Ticket {ticket['id']}: {ticket['status']}."
    answer=client.post('/api/agent/finish',headers=read,json={'answer':response_text,'latency_ms':0}).json()
    assert mine['id'] in answer['message']['content'] and 'OPEN' in answer['message']['content']
    _,_,approval=grant_for(client,who,'Have I approved anything here?')
    context=client.get('/api/agent/context',headers=approval).json()
    assert context['tools']==[] and context['bound_hint']['p1_purpose']=='APPROVAL_EXPLANATION'
    guidance=context['bound_hint']['p1_bank_reply']
    assert client.post('/api/agent/preview',headers=approval,json={'answer':'A pending ticket exists.'}).json()['text']==guidance
    response=client.post('/api/agent/finish',headers=approval,json={'answer':'A pending ticket exists.','latency_ms':0}).json()
    assert response['message']['content']==guidance and mine['id'] not in json.dumps(response['message'])
