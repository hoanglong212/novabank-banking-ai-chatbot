"""Verify release ancestry, retained evidence and the narrow production delta."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
V4 = 'ccc9c4c9194a541531b6265454a30435c098f326'
M12 = 'fcd5b3cbbc0b1810d4e12f73a28dbf706698f8b1'
M12_RELEASE = 'be38eec1a7e87ef6e511c8c6ba672b8764e96951'
CANDIDATE = '70fad79eac523b71a245dc725ecee918539af0a8'


def git(*args):
    return subprocess.check_output(['git','-C',str(ROOT),*args])


def blob(rev, path):
    return git('cat-file','blob',f'{rev}:{path}')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def functions(rev, file):
    source = blob(rev,file).decode()
    return {node.name:ast.get_source_segment(source,node) for node in ast.parse(source).body
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}


def verify():
    for older,newer in [(M12,M12_RELEASE),(M12_RELEASE,V4),(V4,CANDIDATE)]:
        git('merge-base','--is-ancestor',older,newer)
    m12 = json.loads(blob(M12_RELEASE,'research/layer0b/m12_source_freeze.json'))['product_sha256']
    v4 = json.loads(blob(V4,'research/layer0a_v4/source_manifest.json'))['product_sha256']
    historical_evidence = json.loads(blob(V4,'research/layer0a_v4/evidence_sha256.json'))
    for path,meta in historical_evidence.items():
        data = blob(V4,'research/layer0a_v4/'+path)
        assert len(data)==meta['length'] and sha(data)==meta['sha256']
    access = 'backend/app/agent/agent_access.py'
    new = 'backend/app/agent/planner_history.py'
    files = git('diff','--name-only',V4,CANDIDATE,'--','backend/app','agent_service').decode().splitlines()
    assert set(files)=={access,new}
    old_functions = functions(V4,access)
    new_functions = functions(CANDIDATE,access)
    assert old_functions.keys()==new_functions.keys()
    assert [name for name in old_functions if old_functions[name]!=new_functions[name]]==['context']
    assert all(sha(blob(M12,p))==h for p,h in m12.items())
    assert all(sha(blob(V4,p))==h for p,h in v4.items())
    assert not git('diff',V4,CANDIDATE,'--','research/layer0b','research/layer0a_v4')
    changed_from_m12 = [p for p,h in m12.items() if sha(blob(CANDIDATE,p))!=h]
    return dict(baseline=V4, product=CANDIDATE, product_tree=git('rev-parse',CANDIDATE+'^{tree}').decode().strip(),
                m12_release=M12_RELEASE, m12_product=M12, original_m12_files=len(m12),
                differs_from_historical_m12=changed_from_m12, original_v4_files=len(v4),
                verified_v4_evidence=len(historical_evidence), modified_bank_functions=['context'],
                product_sha256={p:sha(blob(CANDIDATE,p)) for p in sorted(set(v4)|set(files))})


if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
