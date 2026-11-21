"""Build an incremental handoff from committed blobs and restore it for verification."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from verify_sources import CANDIDATE, ROOT, V4, git, sha, verify

REF = 'refs/heads/research/layer0-context-min'
ARCHIVES = {
    'v4.zip':'b2eb709cd25185c54101dfb029f8f8a604a2ef5d95248789e743b8992912eb94',
    'm12.zip':'47184eebf3d14fb8d19dc4c41b8b7157e825052059a3f6775aad3002a902c311',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('v4','m12','out'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    verify()
    release = git('rev-parse',REF).decode().strip()
    git('merge-base','--is-ancestor',CANDIDATE,release)
    files = git('diff','--name-only','-z',V4,release).decode().strip('\0').split('\0')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        bundle = work/'context.bundle'
        git('bundle','create',str(bundle),REF,'^'+V4)
        payload = {'git/context.bundle':bundle.read_bytes()}
        for name,source in [('v4.zip',args.v4),('m12.zip',args.m12)]:
            data = source.read_bytes()
            assert sha(data)==ARCHIVES[name]
            payload['prior/'+name] = data
        for path in files:
            payload['source/'+path] = git('cat-file','blob',f'{release}:{path}')
        payload['README.md'] = (
            '# NovaBank context minimization research handoff\n\n'
            f'Delivery {release}\n\nCandidate product {CANDIDATE}\n\nBase {V4}\n\n'
            'Read source/research/layer0_context/REPORT.md and REPRODUCE.md. Begin with a local '
            'checkout containing the exact v4 commit. The verified prior ZIPs and their original restoration '
            'instructions are included. From the checkout run git bundle verify PATH/TO/git/context.bundle, '
            f'then git fetch --no-tags PATH/TO/git/context.bundle {REF}. '
            f'Use git -c core.autocrlf=false worktree add --detach ../context-review {release}. '
            'Verify every extracted payload against MANIFEST.json with SHA-256.\n').encode()
        manifest = {name:dict(bytes=len(data),sha256=sha(data)) for name,data in sorted(payload.items())}
        payload['MANIFEST.json'] = (json.dumps(manifest,indent=2)+'\n').encode()
        with ZipFile(args.out,'x',compression=ZIP_DEFLATED) as z:
            for name,data in sorted(payload.items()):
                z.writestr(name,data)
        with ZipFile(args.out) as z:
            assert not z.testzip() and len(z.namelist())==len(set(z.namelist()))==len(payload)
            assert set(z.namelist())==set(payload)
            observed = json.loads(z.read('MANIFEST.json'))
            assert all(sha(z.read(name))==entry['sha256'] and len(z.read(name))==entry['bytes']
                       for name,entry in observed.items())
            restored = work/'restored.bundle'
            restored.write_bytes(z.read('git/context.bundle'))
            repo = work/'verify.git'
            subprocess.run(['git','init','--bare','-q',str(repo)],check=True)
            def fresh(*args):
                return subprocess.check_output(['git','-C',str(repo),*args])
            fresh('fetch','--quiet','--no-tags',str(ROOT),V4)
            fresh('update-ref','refs/heads/v4',V4)
            fresh('bundle','verify',str(restored))
            fresh('fetch','--quiet','--no-tags',str(restored),REF)
            assert fresh('rev-parse','FETCH_HEAD').decode().strip()==release
            assert fresh('rev-parse','FETCH_HEAD^{tree}')==git('rev-parse',release+'^{tree}')
            for path in files:
                assert fresh('cat-file','blob',f'FETCH_HEAD:{path}')==z.read('source/'+path)
    checksum = hashlib.file_digest(args.out.open('rb'),'sha256').hexdigest()
    args.out.with_suffix('.zip.sha256').write_text(checksum+'  '+args.out.name+'\n',encoding='ascii')
    print(release, len(payload), checksum)


if __name__=='__main__':
    main()
