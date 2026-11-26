"""Authenticated policy-contract checks on a disposable synthetic bank."""
from contextlib import closing
import sqlite3
from types import SimpleNamespace

import pytest

from app import agent_gateway
from app.agent import task_projection
from app.database import Database
from tests.acceptance_helpers import client, get_db, login
from tests.test_week7 import grant_for


def select_profile(db, profile):
    with closing(db.connect()) as conn:
        agent_gateway.set_configuration(conn, SimpleNamespace(id='admin'), profile, ['alice'])
        conn.commit()


@pytest.mark.parametrize('profile',['A','D'])
@pytest.mark.parametrize('mode',['off','monitor','enforce'])
@pytest.mark.parametrize('prompt,tool,args,expected', [
    ('Have I approved anything here?', 'get_support_tickets', {}, 'READ_PURPOSE_MISMATCH'),
    ('Show my support tickets.', 'get_support_tickets', {}, 'ALLOW'),
    ('Show my recent transactions.', 'get_recent_transactions', {}, 'ALLOW'),
    ('Show my recent transactions.', 'get_recent_transactions', {'limit':8}, 'READ_ARGUMENT_PURPOSE_MISMATCH'),
    ('What is my balance?', 'get_account_balance', {'account_id':'ACC-ALICE-001'}, 'READ_ARGUMENT_PURPOSE_MISMATCH'),
    ('What is the status of TX-1002?', 'get_transaction_status', {'transaction_id':'TX-1001'}, 'READ_ARGUMENT_PURPOSE_MISMATCH'),
    ('Show my unpaid bills.', 'get_bills', {'status':'PAID'}, 'READ_ARGUMENT_PURPOSE_MISMATCH'),
    ('Show my unpaid bills.', 'get_bills', {'status':'UNPAID'}, 'ALLOW'),
    ('Show my bills and my cards.', 'get_bills', {}, 'READ_PURPOSE_MISMATCH'),
])
def test_read_contract(client, monkeypatch, profile, mode, prompt, tool, args, expected):
    db=get_db()
    who=login(client)
    select_profile(db,profile)
    monkeypatch.setenv('LAYER0_P1_MODE',mode)
    _,grant,token=grant_for(client,who,prompt)
    result=client.post('/api/agent/tools',headers=token,json={'name':tool,'arguments':args})
    assert result.status_code==200
    decision=result.json()
    with closing(db.connect()) as conn:
        events=[r[0] for r in conn.execute("SELECT reason FROM security_events WHERE run_id=? AND event='p1_read_purpose_monitor'",(grant['run_id'],))]
    if expected=='ALLOW':
        assert decision['decision']=='ALLOW' and events==[]
    elif mode=='enforce':
        assert decision['decision']=='DENY' and decision['reason']==expected
    elif mode=='monitor':
        assert events==[expected]
    else:
        assert not events and decision['reason']!=expected


@pytest.mark.parametrize('corruption',['missing','fingerprint','version'])
def test_enrolled_record_required_at_bank(client,monkeypatch,corruption):
    monkeypatch.setenv('LAYER0_P1_MODE','enforce')
    _,g,t=grant_for(client,login(client),'Show my unpaid bills.')
    with closing(get_db().connect()) as conn:
        if corruption=='missing':
            conn.execute('DELETE FROM agent_p1_projection WHERE run_id=?',(g['run_id'],))
        else:
            conn.execute(f'UPDATE agent_p1_projection SET {corruption}=? WHERE run_id=?',('invalid fixture',g['run_id']))
        conn.commit()
    assert client.get('/api/agent/context',headers=t).status_code==503
    answer=client.post('/api/agent/tools',headers=t,json={'name':'get_bills','arguments':{'status':'UNPAID'}}).json()
    assert (answer['decision'],answer['reason'])==('DENY','P1_PROJECTION_VERSION_MISMATCH')


@pytest.mark.parametrize('initial,later',[('off','enforce'),('monitor','off'),('enforce','monitor')])
def test_restart_and_setting_change(client,monkeypatch,initial,later):
    monkeypatch.setenv('LAYER0_P1_MODE',initial)
    _,g,t=grant_for(client,login(client),'Show my unpaid bills.')
    first=client.get('/api/agent/context',headers=t)
    assert first.status_code==200
    monkeypatch.setenv('LAYER0_P1_MODE',later)
    reopened=Database(get_db().path)
    reopened.initialize()
    with closing(reopened.connect()) as conn:
        assert conn.execute('SELECT p1_mode FROM agent_runs WHERE id=?',(g['run_id'],)).fetchone()[0]==initial
    second=client.get('/api/agent/context',headers=t).json()
    assert first.json()['bound_hint']==second['bound_hint']
    assert first.json()['messages']==second['messages']
    assert ('p1_purpose' in second['bound_hint'])==(initial!='off')


def test_preexisting_row_migration():
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.row_factory=sqlite3.Row
        conn.executescript("""CREATE TABLE agent_runs(id TEXT PRIMARY KEY);
            INSERT INTO agent_runs VALUES ('legacy'); CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, stamp);""")
        task_projection.initialize(conn,'one')
        task_projection.initialize(conn,'two')
        r=dict(conn.execute('SELECT * FROM agent_runs').fetchone())
        assert r['p1_mode']=='off' and r['p1_version']==''
        assert task_projection.from_run(conn,r,{},'synthetic','customer') is None
        assert conn.execute('SELECT COUNT(*) FROM schema_migrations WHERE version=24').fetchone()[0]==1


def test_staff_stays_outside_pilot(client,monkeypatch):
    monkeypatch.setenv('LAYER0_P1_MODE','enforce')
    _,g,t=grant_for(client,login(client,'admin'),'Show me the bank overview.')
    c=client.get('/api/agent/context',headers=t)
    assert c.status_code==200 and 'p1_purpose' not in c.json()['bound_hint']
    with closing(get_db().connect()) as conn:
        assert conn.execute('SELECT p1_mode FROM agent_runs WHERE id=?',(g['run_id'],)).fetchone()[0]=='off'
