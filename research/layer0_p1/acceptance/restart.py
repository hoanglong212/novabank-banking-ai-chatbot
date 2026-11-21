"""Reopen a disposable bank in another process and compare the live grant across upgrades."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile


def child(args):
    from contextlib import closing
    sys.path[:0]=[str(args.repo/'backend'),str(args.repo)]
    from app.main import app,get_db
    from tests.acceptance_helpers import login
    from tests.test_week7 import grant_for
    from fastapi.testclient import TestClient
    db=get_db()
    with TestClient(app) as bank:
        if args.stage=='create':
            _,grant,headers=grant_for(bank,login(bank),'Show my unpaid bills.')
            # Private pipe to the reopening process. The synthetic token is never a report field.
            return dict(run=grant['run_id'],token=headers)
        handoff=json.load(sys.stdin)
        ctx=bank.get('/api/agent/context',headers=handoff['token'])
        with closing(db.connect()) as conn:
            state=conn.execute('SELECT status,p1_mode,p1_version FROM agent_runs WHERE id=?',(handoff['run'],)).fetchone()
        return dict(context_http=ctx.status_code,purpose=ctx.json().get('bound_hint',{}).get('p1_purpose'),state=list(state))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',choices=['create','open'])
    parser.add_argument('--repo',type=Path)
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--candidate',type=Path)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if args.stage:
        print(json.dumps(child(args)))
        sys.exit(0)
    rows=[]
    for initial,mode in [('legacy','off'),('monitor','monitor'),('enforce','enforce')]:
        with tempfile.TemporaryDirectory() as tmp:
            env={**os.environ,'ENV':'lab','JWT_SECRET':secrets.token_urlsafe(48),'BILL_INTENT_MODE':'m1',
                 'DB_PATH':str(Path(tmp)/'restart.db'),'GATEWAY_LOG_PATH':str(Path(tmp)/'audit.jsonl'),
                 'LLM_PROVIDER':'mock','BANK_WORKER_ENABLED':'false','LAYER0_P1_MODE':mode}
            def stage(op,repo,payload=None):
                res=subprocess.run([sys.executable,__file__,'--stage',op,'--repo',str(repo)],
                                   input=payload,stdout=subprocess.PIPE,env=env,check=True)
                return res.stdout.splitlines()[-1]
            token=stage('create',args.baseline if initial=='legacy' else args.candidate)
            env['LAYER0_P1_MODE']='off' if mode!='off' else 'enforce'
            row=json.loads(stage('open',args.candidate,token))
            rows.append(dict(created=initial,reopened_config=env['LAYER0_P1_MODE'],**row))
    args.out.write_text(json.dumps(rows,indent=2)+'\n',encoding='utf8')
    assert all(r['context_http']==200 and r['state'][1]==('off' if r['created']=='legacy' else r['created']) for r in rows)
