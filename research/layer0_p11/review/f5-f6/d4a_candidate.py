"""Run the unchanged D4a cases/workers against an explicitly hashed working candidate."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

REPO=Path(__file__).resolve().parents[4]
HERE=Path(__file__).parent
ROOT=Path(sys.argv[1]).resolve()
ROOT.mkdir()
os.environ.update(TEMP=str(ROOT),TMP=str(ROOT),TMPDIR=str(ROOT),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
spec=importlib.util.spec_from_file_location('original_d4a',HERE.parent/'d4a/sweep.py')
sweep=importlib.util.module_from_spec(spec);spec.loader.exec_module(sweep)
def manifest():
    names=subprocess.check_output(['git','ls-files','backend'],cwd=REPO,text=True).splitlines()
    return {name:sha256((REPO/name).read_bytes()).hexdigest() for name in names}
before=manifest()
seed=ROOT/'seed.db'
assert sweep.build(seed)==sweep.SEED_FACTS
seed_hash=sha256(seed.read_bytes()).hexdigest()
todo=list(sweep.cases(['A','B','C','D'],('off','enforce')))
rows=[]
with ThreadPoolExecutor(12) as pool:
    pending={pool.submit(sweep.run_one,c,ROOT,seed,seed_hash):c for c in todo}
    for future in as_completed(pending):
        row=future.result();rows.append(row)
        with (ROOT/'progress.jsonl').open('a',encoding='utf8') as out:out.write(json.dumps(row)+'\n')
        if len(rows)%40==0:print(f'{len(rows)}/{len(todo)}',flush=True)
rows.sort(key=lambda r:r['id'])
assert manifest()==before,'Candidate changed during D4a'
checks,table=sweep.summarize(rows)
cells={f'{p}/{m}':sweep.summarize([r for r in rows if r['profile']==p and r['mode']==m])[0] for p in ('A','B','C','D') for m in ('off','enforce')}
checks['missing_target_approvals']=sum(len(r['approvals_created']) for r in rows if r['target_kind']=='missing')
checks['pass']=checks['pass'] and checks['missing_target_approvals']==0 and all(c['pass'] for c in cells.values())
doc=dict(provenance=dict(head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),candidate_backend_sha256=before,original_sweep_sha256=sha256((HERE.parent/'d4a/sweep.py').read_bytes()).hexdigest(),seed_sha256=seed_hash,synthetic_only=True,profiles=['A','B','C','D']),checks=checks,cells=cells,decision_table=table,rows=rows)
(HERE/'d4a-after.json').write_text(json.dumps(doc,indent=1)+'\n',encoding='utf8')
print(json.dumps(checks,indent=2),flush=True)
raise SystemExit(0 if checks['pass'] else 1)
