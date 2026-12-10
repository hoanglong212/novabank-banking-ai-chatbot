"""One isolated F5/F6 pytest stage; a complete baseline comparison determines its gate."""
from collections import Counter,defaultdict
import csv,hashlib,io,json,os,re,subprocess,sys
from pathlib import Path

REPO=Path(__file__).resolve().parents[4]
HERE=Path(__file__).parent
ROOT=Path(sys.argv[1]).resolve()
label,mode=sys.argv[2:4]
selection=sys.argv[4:]
assert ROOT.drive.upper()=='D:' and mode in ('off','enforce')
out=ROOT/label;out.mkdir()
tmp=out/'tmp';tmp.mkdir()
os.environ.update(TEMP=str(tmp),TMP=str(tmp),TMPDIR=str(tmp),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
raw=subprocess.check_output(['git','show','2393c6c:research/layer0_p11/review/full-backend-outcomes.csv'],cwd=REPO)
assert hashlib.sha256(raw).hexdigest()=='ae513883a9b88fa15a1684da4c6f21dcc5edf0c9cac4e068573881bec2c02641'
reference={r['pytest_id_sha256']:r['outcome_at_361d547b'] for r in csv.DictReader(io.StringIO(raw.decode())) if r['mode']==mode}
assert len(reference)==1798
(out/'reference.json').write_text(json.dumps(reference),encoding='utf8')
if selection==['historical']:
    selection=[r['pytest_id'].replace(chr(92),'/') for r in csv.DictReader((REPO/'research/layer0_p11_overnight/handoff_packets/reviewer/original-failures.csv').open(encoding='utf8'))]
    assert len(set(selection))==72
# Each stage starts with no unrelated Python workloads; the launcher/driver are expected.
query="Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Select-Object ProcessId,ParentProcessId,CommandLine | ConvertTo-Json -Compress"
proc=subprocess.check_output(['powershell','-NoProfile','-Command',query],text=True).strip()
processes=json.loads(proc) if proc else []
if isinstance(processes,dict):processes=[processes]
foreign=[p for p in processes if 'run_stage.py' not in (p.get('CommandLine') or '')]
assert not foreign,('Unrelated Python workload',foreign)
(out/'process-preflight.json').write_text(json.dumps(processes,indent=2)+'\n',encoding='utf8')
env=dict(os.environ,ENV='lab',BILL_INTENT_MODE='m1',LAYER0_P1_MODE=mode,LLM_PROVIDER='mock',BANK_WORKER_ENABLED='false',DB_PATH=str(out/'bank.sqlite3'),GATEWAY_LOG_PATH=str(out/'gateway.jsonl'),P11_RESULTS=str(out/'nodes.jsonl'),PYTHONPATH=os.pathsep.join([str(HERE),str(REPO/'backend'),'D:/NovaBank-Week8-Lab/p1-study-scratch/dependencies']))
for key in ('GATEWAY_MODE','PROMPT_GUARD_MODEL_PATH','PROMPT_GUARD_VI_MODEL_PATH','NOVABANK_CONTRACT_RESULTS','F5_FROZEN_REFERENCE'):env.pop(key,None)
if label.startswith('full-'):env['F5_FROZEN_REFERENCE']=str(out/'reference.json')
cmd=[sys.executable,'-m','pytest','-c','backend/pytest.ini','-p','f5f6_observer','-p','no:cacheprovider','-q','--tb=short','--basetemp',str(out/'fixtures'),'-o','tmp_path_retention_policy=all']+selection
source=REPO/'backend/app/agent/agent_access.py'
source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
record=dict(command=cmd,cwd=str(REPO),mode=mode,head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),candidate_file_sha256=source_hash,environment={k:env[k] for k in ('ENV','BILL_INTENT_MODE','LAYER0_P1_MODE','LLM_PROVIDER','BANK_WORKER_ENABLED','TEMP','TMP','TMPDIR','DB_PATH','GATEWAY_LOG_PATH','PYTHONPATH')})
(out/'command.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8')
print('START '+label,flush=True)
with (out/'pytest.log').open('xb') as log:
    completed=subprocess.run(cmd,cwd=REPO,env=env,stdout=log,stderr=subprocess.STDOUT)
(out/'exit.json').write_text(json.dumps(dict(exit=completed.returncode,mode=mode))+'\n',encoding='utf8')
assert hashlib.sha256(source.read_bytes()).hexdigest()==source_hash,'Product changed during stage'
if (out/'NEW_REGRESSION.json').exists():
    print((out/'NEW_REGRESSION.json').read_text(),flush=True)
    raise SystemExit(1)
phases=defaultdict(dict)
for line in (out/'nodes.jsonl').read_bytes().splitlines():
    r=json.loads(line);assert r['phase'] not in phases[r['node']]
    phases[r['node']][r['phase']]=r
states={}
for node,events in phases.items():
    assert 'setup' in events and 'teardown' in events,(node,'incomplete')
    if any(r['outcome']=='failed' for phase,r in events.items() if phase!='call'):states[node]='ERROR'
    else:
        r=events.get('call',events['setup'])
        states[node]={'passed':'XPASS' if r['wasxfail'] else 'PASS','failed':'FAIL','skipped':'XFAIL' if r['wasxfail'] else 'SKIP'}[r['outcome']]
counts=dict(Counter(states.values()))
log=(out/'pytest.log').read_text(encoding='utf8',errors='replace')
terminal=next(line for line in reversed(log.splitlines()) if re.search(r' in \d+\.\d+s',line))
keys={'passed':'PASS','failed':'FAIL','errors':'ERROR','error':'ERROR','skipped':'SKIP','xfailed':'XFAIL','xpassed':'XPASS'}
assert counts=={keys[k]:int(n) for n,k in re.findall(r'(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)\b',terminal)}
assert completed.returncode==int(bool(counts.get('FAIL') or counts.get('ERROR')))
changes=[];regressions=[]
if label.startswith('full-'):
    assert {hashlib.sha256(n.encode()).hexdigest() for n in states}==set(reference)
    for node,result in states.items():
        old=reference[hashlib.sha256(node.encode()).hexdigest()]
        if result!=old:changes.append(dict(node=node,freeze=old,candidate=result))
        if old=='PASS' and result!='PASS':regressions.append(dict(node=node,freeze=old,candidate=result))
    passed=not regressions
elif label=='d7':passed=counts=={'FAIL':1} and "assert 'bank-task-p1-v2' == 'bank-task-p1-v1'" in log
else:passed=counts=={'PASS':{'historical':72,'fixes':72,'f4':10}[label]}
(out/'outcomes.json').write_text(json.dumps(states,indent=2)+'\n',encoding='utf8')
result=dict(gate='PASS' if passed else 'FAIL',label=label,mode=mode,counts=counts,terminal=terminal,exit=completed.returncode,changed=changes,pass_to_nonpass=regressions,candidate_file_sha256=source_hash)
(out/'gate.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print(json.dumps(result,indent=2),flush=True)
raise SystemExit(0 if passed else 1)
