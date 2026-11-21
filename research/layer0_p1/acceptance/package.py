"""Build a portable, checksummed research delta and verify both restored Git refs."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from verify import BASE, PRODUCT, CORRECTION, ROOT, git, sha, verify

RESEARCH='refs/heads/research/layer0-p1-integration'
FIX='refs/heads/research/layer0-p1-audit-registration'
PREREQUISITE='cab67bfa047faa058689e98c48b0e8d418e81125'


def prior_history(data, bundles):
    with ZipFile(BytesIO(data)) as archive:
        for name in archive.namelist():
            if name.endswith('.zip'):
                prior_history(archive.read(name), bundles)
            elif name.endswith('.bundle'):
                key=Path(name).name
                payload=archive.read(name)
                assert bundles.setdefault(key,payload)==payload


def main():
    parser=argparse.ArgumentParser()
    for name in ('p1','context','out'):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    verify(args.p1,args.context)
    head=git('rev-parse',RESEARCH).decode().strip()
    git('merge-base','--is-ancestor',PRODUCT,head)
    assert git('rev-parse',FIX).decode().strip()==CORRECTION
    files=git('diff','--name-only','-z',BASE,head).decode().strip('\0').split('\0')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        temp=Path(tmp)
        bundle=temp/'research.bundle'
        git('bundle','create',str(bundle),RESEARCH,FIX,'^'+BASE)
        data={'git/research.bundle':bundle.read_bytes(),'prior/context.zip':args.context.read_bytes(),
              'prior/p1.zip':args.p1.read_bytes(),'correction/registry.patch':git('diff','--binary',PRODUCT,CORRECTION)}
        for name in files:
            data['source/'+name]=git('cat-file','blob',head+':'+name)
        data['README.md']=(
            '# NovaBank P1 integration handoff\n\n'
            f'Research delivery {head}\n\nFrozen P1 product {PRODUCT}\n\nRegistry-only correction {CORRECTION}\n\n'
            'See source/research/layer0_p1/acceptance/REPORT.md and REPRODUCE.md. Verify all files against MANIFEST.json. '
            f'The external Git prerequisite is {PREREQUISITE}. Follow the README files inside prior/context.zip to restore M1.2, Layer 0a, v2, v3, v4 and the context release. '
            'The incremental source overlay requires that full checkout. Both research refs were restored during packaging from that prerequisite and the embedded archives. '
            f'Run git bundle verify PATH/TO/git/research.bundle and git fetch --no-tags PATH/TO/git/research.bundle {RESEARCH} {FIX}. '
            f'Then run git -c core.autocrlf=false worktree add --detach ../p1-review {head}. '
            'The original handoffs and both research refs are included.\n').encode()
        meta={n:{'sha256':sha(b),'bytes':len(b)} for n,b in sorted(data.items())}
        data['MANIFEST.json']=(json.dumps(meta,indent=2)+'\n').encode()
        with ZipFile(args.out,'x',compression=ZIP_DEFLATED) as z:
            for n,b in sorted(data.items()):
                z.writestr(n,b)
        with ZipFile(args.out) as z:
            assert not z.testzip() and set(z.namelist())==set(data) and len(z.namelist())==len(data)
            manifest=json.loads(z.read('MANIFEST.json'))
            for n,m in manifest.items():
                b=z.read(n)
                assert len(b)==m['bytes'] and sha(b)==m['sha256']
            restored=temp/'from-zip.bundle'
            restored.write_bytes(z.read('git/research.bundle'))
            bare=temp/'review.git'
            subprocess.run(['git','init','--bare','-q',str(bare)],check=True)
            def clean(*args):
                return subprocess.check_output(['git','-C',str(bare),*args])
            clean('fetch','-q','--no-tags',str(ROOT),PREREQUISITE+':refs/heads/prerequisite')
            bundles={}
            prior_history(z.read('prior/context.zip'),bundles)
            chain=['NovaBank_M12.bundle','NovaBank-Layer0a.bundle','NovaBank-Layer0a-v2.bundle',
                   'NovaBank-Layer0a-v3.bundle','NovaBank-Layer0a-v4.bundle','context.bundle']
            assert set(chain)==set(bundles)
            for name in chain:
                historical=temp/name
                historical.write_bytes(bundles[name])
                clean('bundle','verify',str(historical))
                revision,ref=clean('bundle','list-heads',str(historical)).decode().split()
                assert ref.startswith('refs/heads/research/')
                clean('fetch','-q','--no-tags',str(historical),ref+':'+ref)
                assert clean('rev-parse',ref).decode().strip()==revision
            assert clean('rev-parse','refs/heads/research/layer0-context-min').decode().strip()==BASE
            clean('bundle','verify',str(restored))
            for ref,rev in [(RESEARCH,head),(FIX,CORRECTION)]:
                clean('fetch','-q','--no-tags',str(restored),ref)
                assert clean('rev-parse','FETCH_HEAD').decode().strip()==rev
                assert clean('rev-parse','FETCH_HEAD^{tree}')==git('rev-parse',rev+'^{tree}')
            for name in files:
                assert clean('cat-file','blob',head+':'+name)==z.read('source/'+name)
    checksum=sha(args.out.read_bytes())
    args.out.with_suffix('.zip.sha256').write_text(checksum+'  '+args.out.name+'\n',encoding='ascii')
    print(head,len(data),checksum)


if __name__=='__main__':
    main()
