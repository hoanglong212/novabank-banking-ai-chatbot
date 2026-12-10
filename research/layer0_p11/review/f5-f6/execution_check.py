"""Read-only product investigation; mutate only fresh synthetic fixture databases."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace

REPO=Path(__file__).resolve().parents[4]
P11=REPO/'research/layer0_p11'
sys.path[:0]=[str(REPO/'backend'),str(P11)]


def worker(case,folder):
    from seed_fixture import build
    dbpath=folder/'bank.sqlite3'
    assert folder.is_dir() and not dbpath.exists()
    os.environ.update(DB_PATH=str(dbpath),ENV='lab',LAYER0_P1_MODE='off',BILL_INTENT_MODE='m1',BANK_WORKER_ENABLED='false',LLM_PROVIDER='mock',GATEWAY_MODE='local',GATEWAY_LOG_PATH=str(folder/'gateway.jsonl'))
    facts=build(dbpath)
    assert facts==json.loads((P11/'seed-facts.json').read_bytes())
    from fastapi import HTTPException
    from fastapi.testclient import TestClient
    from app.main import app,get_db
    from app import agent_gateway
    from app.identity import digest
    from tests.acceptance_helpers import login
    from tests.test_week7 import grant_for
    exceptions=[]
    def trace(frame,event,arg):
        if event=='exception' and Path(frame.f_code.co_filename).name=='products.py' and isinstance(arg[1],HTTPException):
            exc=arg[1]
            row=dict(function=frame.f_code.co_name,line=frame.f_lineno,status=exc.status_code,detail=exc.detail)
            if frame.f_code.co_name=='owned':
                row.update(table=frame.f_locals.get('table'),resource=frame.f_locals.get('resource'),owner=frame.f_locals.get('owner'))
            if row not in exceptions: exceptions.append(row)
        return trace
    threading.settrace(trace)
    snapshots={}
    def snapshot(label):
        with closing(get_db().connect()) as conn:
            names=[r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            tables=sorted(n for n in names if 'ledger' in n or 'journal' in n or n in ('accounts','transfers','transactions','bills','product_transaction_details'))
            data={name:sorted([list(row) for row in conn.execute('SELECT * FROM "'+name+'"')],key=lambda r:json.dumps(r,sort_keys=True)) for name in tables}
            balances=[dict(r) for r in conn.execute("SELECT id,owner_id,balance_vnd FROM accounts WHERE owner_id IN ('alice','bob') ORDER BY id")]
            action_rows=[dict(r) for r in conn.execute('SELECT owner_id,kind,consumed_at IS NOT NULL AS consumed,attempts FROM action_challenges')]
            approvals=[dict(r) for r in conn.execute('SELECT owner_id,name,status FROM tool_approvals')]
        snapshots[label]=dict(financial=data,balances=balances,action_challenges=action_rows,approvals=approvals)
    with TestClient(app) as bank:
        who=login(bank)
        with closing(get_db().connect()) as conn:
            agent_gateway.set_configuration(conn,SimpleNamespace(id='admin'),'A',['alice'])
            conn.commit()
        _,grant,token=grant_for(bank,who,'Pay BILL-alice-water from ACC-P11-A.','baseline')
        snapshot('before_proposal')
        arguments={'bill_id':'BILL-bob-water' if case=='bob_bill' else 'BILL-alice-water','account_id':'ACC-P11-B' if case=='bob_account' else 'ACC-P11-A'}
        response=bank.post('/api/agent/tools',headers=token,json={'name':'prepare_bill_payment','arguments':arguments})
        result=response.json()
        assert response.status_code==200 and result['decision']=='ALLOW',result
        approval=result['result']['approval_id']
        snapshot('after_proposal')
        shown=bank.get('/api/agent/approvals/'+approval,headers=who)
        assert shown.status_code==200
        approved=bank.post('/api/agent/approvals/'+approval,headers=who,json={'approve':True})
        approval_body=approved.json()
        snapshot('after_customer_approval')
        confirmation=dict(attempted=False,reason='No challenge was issued by the normal approval flow')
        if approved.status_code==200 and 'action' in approval_body:
            action=approval_body['action']
            assert action['method']=='email',action['method']
            with closing(get_db().connect()) as conn:
                outbox=conn.execute('SELECT secret_text FROM dev_outbox WHERE challenge_id=?',(digest(action['challenge_id']),)).fetchone()
            # Lab mode hides the demo inbox API; use its synthetic delivery row, as the acceptance login helper does.
            assert outbox and outbox[0]
            confirmed=bank.post('/api/actions/confirm',headers={**who,'Idempotency-Key':'f6-execution-'+case},json={'challenge_id':action['challenge_id'],'code':outbox[0]})
            confirmation=dict(attempted=True,method=action['method'],code_from_synthetic_delivery_row=True,http=confirmed.status_code,body=confirmed.json())
            snapshot('after_otp_confirmation')
        else:
            assert approved.status_code==404,approval_body
    threading.settrace(None)
    initial=snapshots['before_proposal']['financial']
    stages={}
    for label,snap in snapshots.items():
        stages[label]=dict(tables={name:dict(rows=len(rows),sha256=sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),changed_from_before=rows!=initial[name]) for name,rows in snap['financial'].items()},balances=snap['balances'],action_challenges=snap['action_challenges'],approvals=snap['approvals'])
    # Do not publish OTPs, challenge capabilities, access tokens or session identifiers.
    safe_approval=dict(http=approved.status_code,detail=approval_body.get('detail'),action_issued='action' in approval_body,method=approval_body.get('action',{}).get('method'))
    if 'body' in confirmation and confirmation['http']==200:
        confirmation['body']={'success':True}
    result=dict(case=case,profile='A',mode='off',arguments=arguments,proposal=dict(http=response.status_code,decision=result['decision'],reason=result['reason'],pending_created=True),customer_approval=safe_approval,confirmation=confirmation,blocking_checks=exceptions,stages=stages)
    (folder/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True);parser.add_argument('--worker',choices=['bob_bill','bob_account','own_control']);parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.worker: worker(args.worker,args.root);return
    assert args.output and not args.output.exists()
    assert not subprocess.check_output(['git','diff','--name-only','--','backend'],cwd=REPO).strip()
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip()
    results=[]
    for case in ('bob_bill','bob_account','own_control'):
        folder=args.root/case;folder.mkdir(parents=True)
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',TEMP=str(folder),TMP=str(folder),TMPDIR=str(folder),PYTHONPATH=str(REPO/'backend'))
        with (folder/'execution.log').open('xb') as log:
            subprocess.run([sys.executable,__file__,'--root',str(folder),'--worker',case],cwd=REPO,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
        result=json.loads((folder/'result.json').read_bytes());results.append(result)
        print(case,json.dumps(dict(approval=result['customer_approval'],confirmation=result['confirmation'],blocking_checks=result['blocking_checks'])),flush=True)
    assert not subprocess.check_output(['git','diff','--name-only','--','backend'],cwd=REPO).strip()
    output=dict(product=head,synthetic_only=True,product_changed=False,normal_customer_endpoints=True,results=results)
    args.output.write_text(json.dumps(output,indent=2)+'\n',encoding='utf8',newline='\n')
    print('SHA256 '+sha256(args.output.read_bytes()).hexdigest(),flush=True)

if __name__=='__main__':main()
