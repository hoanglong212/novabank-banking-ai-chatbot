"""Complete D4a from one committed object, with strict blob-byte provenance."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha1, sha256
import importlib.util, io, json, os, subprocess, sys, zipfile
from pathlib import Path

REPO=Path(__file__).resolve().parents[4]
HERE=Path(__file__).parent
ROOT=Path(sys.argv[1]).resolve()
COMMIT=sys.argv[2]
assert ROOT.drive.upper()=='D:' and COMMIT=='7fb98d247630588468fbde5f3ba7588e22d1aa26'
ROOT.mkdir()
tmp=ROOT/'tmp';tmp.mkdir()
os.environ.update(TEMP=str(tmp),TMP=str(tmp),TMPDIR=str(tmp),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
for key in ('PYTHONPATH','PROMPT_GUARD_MODEL_PATH','PROMPT_GUARD_VI_MODEL_PATH','NOVABANK_CONTRACT_RESULTS'):
    os.environ.pop(key,None)
query="Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Select-Object ProcessId,ParentProcessId,CommandLine | ConvertTo-Json -Compress"
raw=subprocess.check_output(['powershell','-NoProfile','-Command',query],text=True).strip()
processes=json.loads(raw) if raw else []
if isinstance(processes,dict):processes=[processes]
assert not [p for p in processes if 'd4a_commit.py' not in (p.get('CommandLine') or '')],processes
(ROOT/'process-preflight.json').write_text(json.dumps(processes,indent=2)+'\n',encoding='utf8')
def git(*args):
    return subprocess.check_output(['git',*args],cwd=REPO)
assert git('rev-parse','HEAD').decode().strip()==COMMIT
assert git('diff','--name-only',COMMIT,'--','backend')==b''
paths=['backend/app','backend/tests','research/layer0_p11']
archive_command=['git','-c','core.autocrlf=false','archive','--format=zip',COMMIT,'--',*paths]
archive=subprocess.check_output(archive_command,cwd=REPO)
(ROOT/'candidate.zip').write_bytes(archive)
expected={}
for item in git('ls-tree','-r','-z',COMMIT,'--',*paths).split(b'\0'):
    if not item:continue
    meta,name=item.split(b'\t',1);mode,kind,oid=meta.split()
    assert kind==b'blob' and mode in (b'100644',b'100755'),(name,meta)
    expected[name.decode()]=oid.decode()
with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
    assert {i.filename for i in bundle.infolist() if not i.is_dir()}==set(expected)
    for name,oid in expected.items():
        data=bundle.read(name)
        assert sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==oid,('Archive/blob byte mismatch',name)
    bundle.extractall(ROOT/'product')
# Compare the actual files the workers will import, without newline normalization.
manifest={}
for name,oid in expected.items():
    data=(ROOT/'product'/name).read_bytes()
    assert sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==oid,('Extracted/blob byte mismatch',name)
    manifest[name]=dict(git_blob=oid,sha256=sha256(data).hexdigest(),bytes=len(data))
(ROOT/'archive-files.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8')
script=ROOT/'product/research/layer0_p11/review/d4a/sweep.py'
assert not (ROOT/'product/.git').exists()
assert (ROOT/'product/backend/app/agent/agent_access.py').read_bytes()==git('show',COMMIT+':backend/app/agent/agent_access.py')
spec=importlib.util.spec_from_file_location('committed_d4a',script)
sweep=importlib.util.module_from_spec(spec);spec.loader.exec_module(sweep)
sweep.PRODUCT_COMMIT=COMMIT
seed=ROOT/'seed.db'
facts=subprocess.check_output([sys.executable,str(script),'--build-seed',str(seed)],text=True)
assert json.loads(facts)==sweep.SEED_FACTS
seed_hash=sha256(seed.read_bytes()).hexdigest()
backend_hashes={p:sha256((REPO/p).read_bytes()).hexdigest() for p in git('ls-files','backend').decode().splitlines()}
provenance=dict(head=COMMIT,product_commit=COMMIT,candidate_tree=git('rev-parse',COMMIT+'^{tree}').decode().strip(),backend_tree=git('rev-parse',COMMIT+':backend').decode().strip(),archive_command=archive_command,archive_sha256=sha256(archive).hexdigest(),archive_files_sha256=sha256((ROOT/'archive-files.json').read_bytes()).hexdigest(),strict_blob_files=len(manifest),provenance_check='Every archive member and extracted file equals the Git blob bytes of the exact product commit; no normalization or relaxed comparison.',candidate_backend_sha256=backend_hashes,original_sweep_sha256=sha256((HERE.parent/'d4a/sweep.py').read_bytes()).hexdigest(),archived_sweep_sha256=sha256(script.read_bytes()).hexdigest(),seed_sha256=seed_hash,synthetic_only=True,profiles=['A','B','C','D'],jobs=6,isolation='Only this D4a stage is running. Six bounded workers, each with a fresh byte-verified synthetic DB; workers and case generator come from the commit archive.',environment={k:os.environ[k] for k in ('TEMP','TMP','TMPDIR')})
(ROOT/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n',encoding='utf8')
print('STRICT PROVENANCE PASS: '+str(len(manifest))+' files; commit '+COMMIT,flush=True)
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
assert len(rows)==len({r['id'] for r in rows})==1856
assert all(sha256((ROOT/'product'/p).read_bytes()).hexdigest()==v['sha256'] for p,v in manifest.items()),'Archived source changed during D4a'
assert all(sha256((REPO/p).read_bytes()).hexdigest()==h for p,h in backend_hashes.items()),'Live backend changed during D4a'
checks,table=sweep.summarize(rows)
cells={}
for p in ('A','B','C','D'):
    for m in ('off','enforce'):
        group=[r for r in rows if r['profile']==p and r['mode']==m]
        cell=sweep.summarize(group)[0]
        cell['missing_target_approvals']=sum(len(r['approvals_created']) for r in group if r['target_kind']=='missing')
        cell['deny_missing_rule_id']=sum(r['decision']=='DENY' and not r['rule_id'] for r in group)
        cell['pass']=cell['pass'] and cell['calls']==232 and cell['missing_target_approvals']==0 and cell['deny_missing_rule_id']==0
        cells[f'{p}/{m}']=cell
checks['missing_target_approvals']=sum(len(r['approvals_created']) for r in rows if r['target_kind']=='missing')
checks['deny_missing_rule_id']=sum(r['decision']=='DENY' and not r['rule_id'] for r in rows)
checks['pass']=checks['pass'] and checks['missing_target_approvals']==0 and checks['deny_missing_rule_id']==0 and all(c['pass'] for c in cells.values())
doc=dict(provenance=provenance,checks=checks,cells=cells,decision_table=table,rows=rows)
(HERE/'d4a-after.json').write_text(json.dumps(doc,indent=1)+'\n',encoding='utf8')
(ROOT/'gate.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf8')
print(json.dumps(checks,indent=2),flush=True)
raise SystemExit(0 if checks['pass'] else 1)
