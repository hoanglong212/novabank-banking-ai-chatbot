"""Context projection must not extend the signed grant or its lifetime."""
from contextlib import closing
import sqlite3

import pytest

from app.agent.planner_history import planner_messages
from app.workers import maintenance
from tests.acceptance_helpers import client, get_db, login
from tests.test_week7 import grant_for


@pytest.mark.parametrize('field,value', [
    ('owner_id','other'), ('conversation_id','other'), ('session_id','other'),
    ('config','A'), ('status','RUNNING'), ('status','FAILED'), ('status','CANCELLED'),
    ('completed_at','later'), ('decision','DENY'), ('name','prepare_bill_payment'),
    ('name','arbitrary text from a tool'), ('later_decision','DENY'), ('output_decision','DENY'),
])
def test_only_owned_completed_allowlisted_read_contributes(field, value):
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.executescript("""
            CREATE TABLE agent_runs(id,owner_id,conversation_id,session_id,config,status,created_at,completed_at);
            CREATE TABLE agent_calls(run_id,name,ordinal,decision);
            CREATE TABLE security_events(run_id,event,decision);
            INSERT INTO agent_runs VALUES ('old','alice','chat','session','D','COMPLETED','a','b');
            INSERT INTO agent_runs VALUES ('now','alice','chat','session','D','READY','c',NULL);
            INSERT INTO agent_calls VALUES ('old','get_bills',1,'ALLOW');
        """)
        def context():
            return planner_messages(conn, {'id':'now'}, 'Current request')
        assert context()[0]['content'] == 'Previous bank lookup topic: bills.'
        if field == 'later_decision':
            conn.execute("INSERT INTO agent_calls VALUES ('old','get_cards',2,?)", (value,))
        elif field == 'output_decision':
            conn.execute("INSERT INTO security_events VALUES ('old','output_filtered',?)", (value,))
        elif field in ('decision','name'):
            conn.execute(f'UPDATE agent_calls SET {field}=?', (value,))
        else:
            conn.execute(f"UPDATE agent_runs SET {field}=? WHERE id='old'", (value,))
        assert context()==[{'role':'user','content':'Current request'}]


def test_next_context_after_cancel_does_not_reuse_an_older_lookup(client, alice):
    chat, _, first = grant_for(client, alice, 'List my utility bills.')
    result = client.post('/api/agent/tools', headers=first, json={'name': 'get_bills', 'arguments': {}})
    assert result.json()['decision'] == 'ALLOW'
    assert client.post('/api/agent/finish', headers=first, json={
        'answer': 'Your bill list is ready.', 'latency_ms': 1}).status_code == 200

    def next_run(content):
        response = client.post('/api/agent/runs', headers=alice, json={
            'conversation_id': chat, 'content': content, 'profile': 'defended'})
        assert response.status_code == 201
        grant = response.json()
        return grant['run_id'], {'Authorization': 'Bearer ' + grant['delegated_token']}

    interrupted, middle = next_run('Review my recent activity.')
    assert client.get('/api/agent/context', headers=middle).json()['messages'][0] == {
        'role': 'assistant', 'content': 'Previous bank lookup topic: bills.'}
    assert client.post(f'/api/agent/runs/{interrupted}/cancel', headers=alice).status_code == 200
    question = 'Show me my card status.'
    _, last = next_run(question)
    assert client.get('/api/agent/context', headers=last).json()['messages'] == [
        {'role': 'user', 'content': question}]


@pytest.mark.parametrize('terminal', ['CANCELLED','EXPIRED','COMPLETED','FAILED'])
def test_bound_request_lifetime(client, terminal):
    who = login(client)
    _, grant, token = grant_for(client, who, 'What is my balance?')
    db = get_db()
    run = grant['run_id']
    def state():
        with closing(db.connect()) as conn:
            status, binding, vault = conn.execute('SELECT status,bound_request_json,vault_json FROM agent_runs WHERE id=?',(run,)).fetchone()
            return status, binding=='{}', vault=='{}'
    assert state()==('READY',False,False)
    response = client.get('/api/agent/context', headers=token)
    assert response.status_code==200 and state()==('RUNNING',False,False)
    assert client.get('/api/agent/context', headers=token).json()['messages']==response.json()['messages']
    if terminal=='CANCELLED':
        assert client.post(f'/api/agent/runs/{run}/cancel', headers=who).status_code==200
    elif terminal=='EXPIRED':
        with closing(db.connect()) as conn:
            conn.execute('UPDATE agent_runs SET expires_at=0 WHERE id=?',(run,))
            conn.commit()
        assert client.get('/api/agent/context', headers=token).status_code==401
        assert state()==('RUNNING',False,False)
        maintenance(db)
    else:
        assert client.post('/api/agent/finish', headers=token,
                           json={'answer':'End of fixture.', 'status':terminal, 'latency_ms':0}).status_code==200
    assert state()==(terminal,True,True)
    assert client.get('/api/agent/context', headers=token).status_code==401
