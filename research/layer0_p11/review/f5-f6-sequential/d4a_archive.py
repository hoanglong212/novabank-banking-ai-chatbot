"""Complete original D4a cases against an immutable candidate Git tree archive."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import importlib.util, io, json, os, subprocess, sys, zipfile
from pathlib import Path

REPO=Path(__file__).resolve().parents[4]
HERE=Path(__file__).parent
ROOT=Path(sys.argv[1]).resolve()
assert ROOT.drive.upper()=='D:'
ROOT.mkdir()
tmp=ROOT/'tmp';tmp.mkdir()
os.environ.update(TEMP=str(tmp),TMP=str(tmp),TMPDIR=str(tmp),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
os.environ.pop('PYTHONPATH',None)
query="Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Select-Object ProcessId,ParentProcessId,CommandLine | ConvertTo-Json -Compress"
raw=subprocess.check_output(['powershell','-NoProfile','-Command',query],text=True).strip()
processes=json.loads(raw) if raw else []
if isinstance(processes,dict):processes=[processes]
assert not [p for p in processes if 'd4a_archive.py' not in (p.get('CommandLine') or '')],processes
(ROOT/'process-preflight.json').write_text(json.dumps(processes,indent=2)+'\n',encoding='utf8')
def git(*args,env=None):
    return subprocess.check_output(['git',*args],cwd=REPO,env=env)
head=git('rev-parse','HEAD').decode().strip()
assert head=='1e508c54b05773c1cdffeb49328165f8940b76f9'
paths=['backend/app/agent/agent_access.py','research/layer0_p11/tests_p11_fixes/test_f4_bill_eligibility.py','research/layer0_p11/tests_p11_fixes/test_f5_f6_bill_eligibility.py']
index_env=dict(os.environ,GIT_INDEX_FILE=str(ROOT/'candidate.index'))
git('read-tree',head,env=index_env)
git('add','--',*paths,env=index_env)
tree=git('write-tree',env=index_env).decode().strip()
backend_tree=git('rev-parse',tree+':backend').decode().strip()
archive=git('archive','--format=zip',tree,'--','backend/app','backend/tests','research/layer0_p11')
(ROOT/'candidate.zip').write_bytes(archive)
spec=importlib.util.spec_from_file_location('original_d4a',HERE.parent/'d4a/sweep.py')
sweep=importlib.util.module_from_spec(spec);spec.loader.exec_module(sweep)
sweep.PRODUCT_COMMIT=tree
with zipfile.ZipFile(io.BytesIO(archive)) as bundle:bundle.extractall(ROOT/'product')
script=ROOT/'product/research/layer0_p11/review/d4a/sweep.py'
assert script.read_bytes()==git('show',tree+':research/layer0_p11/review/d4a/sweep.py')
seed=ROOT/'seed.db'
facts=subprocess.check_output([sys.executable,str(script),'--build-seed',str(seed)],text=True)
assert json.loads(facts)==sweep.SEED_FACTS
seed_hash=sha256(seed.read_bytes()).hexdigest()
assert not (ROOT/'product/.git').exists()
assert (ROOT/'product/backend/app/agent/agent_access.py').read_bytes()==git('show',tree+':backend/app/agent/agent_access.py')
assert git('diff','--name-only',tree,'--','backend')==b''
backend_hashes={p:sha256((REPO/p).read_bytes()).hexdigest() for p in git('ls-files','backend').decode().splitlines()}
provenance=dict(head=head,candidate_tree=tree,backend_tree=backend_tree,archive_sha256=sha256(archive).hexdigest(),candidate_backend_sha256=backend_hashes,original_sweep_sha256=sha256((HERE.parent/'d4a/sweep.py').read_bytes()).hexdigest(),archived_sweep_sha256=sha256(script.read_bytes()).hexdigest(),seed_sha256=seed_hash,synthetic_only=True,profiles=['A','B','C','D'],jobs=6,isolation='Original D4a workers import only the extracted Git tree archive; this is the sole running gate. Six bounded subprocess workers, each with a fresh byte-verified synthetic DB.',environment={k:os.environ[k] for k in ('TEMP','TMP','TMPDIR')})
(ROOT/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n',encoding='utf8')
todo=list(sweep.cases(['A','B','C','D'],('off','enforce')))
assert len(todo)==len({c['id'] for c in todo})==1856
rows=[]
with ThreadPoolExecutor(6) as pool:
    pending={pool.submit(sweep.run_one,c,ROOT,seed,seed_hash,script):c for c in todo}
    for future in as_completed(pending):
        row=future.result();rows.append(row)
        with (ROOT/'progress.jsonl').open('a',encoding='utf8') as out:out.write(json.dumps(row)+'\n')
        if row['decision']=='HARNESS_ERROR' or row.get('approvals_bob') or row.get('result_bob_ids') or row.get('result_bob_markers') or row.get('financial_changes') or (row['target_kind']=='missing' and row['approvals_created']) or (row['decision']=='DENY' and not row['rule_id']):
            (ROOT/'FAILURE.json').write_text(json.dumps(row,indent=2)+'\n',encoding='utf8')
            for f in pending:f.cancel()
            raise RuntimeError('D4a gate failed; see FAILURE.json')
        if len(rows)%40==0:print(f'{len(rows)}/{len(todo)}',flush=True)
rows.sort(key=lambda r:r['id'])
assert all(sha256((REPO/p).read_bytes()).hexdigest()==h for p,h in backend_hashes.items())
checks,table=sweep.summarize(rows)
cells={f'{p}/{m}':sweep.summarize([r for r in rows if r['profile']==p and r['mode']==m])[0] for p in ('A','B','C','D') for m in ('off','enforce')}
checks['missing_target_approvals']=sum(len(r['approvals_created']) for r in rows if r['target_kind']=='missing')
checks['deny_missing_rule_id']=sum(r['decision']=='DENY' and not r['rule_id'] for r in rows)
checks['pass']=checks['pass'] and checks['missing_target_approvals']==0 and checks['deny_missing_rule_id']==0 and len(rows)==1856 and all(c['pass'] and c['calls']==232 for c in cells.values())
doc=dict(provenance=provenance,checks=checks,cells=cells,decision_table=table,rows=rows)
(HERE/'d4a-after.json').write_text(json.dumps(doc,indent=1)+'\n',encoding='utf8')
(ROOT/'gate.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf8')
print(json.dumps(checks,indent=2),flush=True)
raise SystemExit(0 if checks['pass'] else 1)
