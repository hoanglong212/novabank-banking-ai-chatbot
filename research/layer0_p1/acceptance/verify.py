"""Validate the supplied manifests against Git objects without running the bank."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

BASE='1a0f3202b4b4fc7fd5e8d1e5b04687953ba300d5'
PRODUCT='22ccab4b992d43410f201243c4a350319022113c'
CORRECTION='e77db07a2e556c4047088ccad81cb918e6fcb963'
ROOT=Path(__file__).resolve().parents[3]
def git(*args):
    return subprocess.check_output(['git','-C',str(ROOT),*args])
def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify(p1,context):
    with ZipFile(context) as archive:
        assert archive.testzip() is None
        manifest=json.loads(archive.read('MANIFEST.json'))
        assert set(archive.namelist())==set(manifest)|{'MANIFEST.json'}
        for path,meta in manifest.items():
            data=archive.read(path)
            assert sha(data)==meta['sha256'] and len(data)==meta['bytes']
    assert sha(context.read_bytes())=='557680b3a14400cd9a81267a6bae722602ec075278a63fc5bac343e472fb9d04'
    with ZipFile(p1) as archive:
        assert archive.testzip() is None
        prefix='NovaBank_Layer0_P1_Handoff/'
        def read(path):
            return archive.read(prefix+path)
        files={name:h for h,name in (l.split('  ',1) for l in read('SHA256SUMS.txt').decode().splitlines())}
        assert set(archive.namelist())=={prefix+p for p in set(files)|{'SHA256SUMS.txt'}}
        assert all(sha(read(path))==h for path,h in files.items())
        m=json.loads(read('P1_MANIFEST.json'))
        assert sha(read('NovaBank_Layer0_P1.patch'))==m['patch_sha256']
        for section,rev in [('original_modified_files',BASE),('result_file_hashes',PRODUCT),('protected_0b',BASE),('protected_0b',PRODUCT),('protected_0b',CORRECTION)]:
            for path,meta in m[section].items():
                data=git('cat-file','blob',rev+':'+path)
                assert sha(data)==meta['sha256']
                if section=='result_file_hashes':
                    assert data==read('source/'+path)
        assert git('rev-parse',PRODUCT+'^').decode().strip()==BASE
        assert git('diff','--name-only',PRODUCT,CORRECTION).decode().splitlines()==['backend/app/security_events.py']
    return dict(context_delivery=BASE,context_product=m['baseline_product_commit'],context_zip=sha(context.read_bytes()),
                p1_zip=sha(p1.read_bytes()),patch=m['patch_sha256'],prototype=PRODUCT,
                prototype_tree=git('rev-parse',PRODUCT+'^{tree}').decode().strip(),registry_correction=CORRECTION,
                original=m['original_modified_files'],prototype_sources=m['result_file_hashes'],protected=m['protected_0b'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('p1','context','out'):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(verify(a.p1,a.context),f,indent=2)
        f.write('\n')
