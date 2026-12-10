"""Package only public verification outputs; keep synthetic DBs and vaults outside Git."""
from hashlib import sha256
import json, shutil, sys
from pathlib import Path
HERE=Path(__file__).parent
ROOT=Path(sys.argv[1]).resolve()
shutil.copyfile(ROOT/'d4a/process-preflight.json',HERE/'d4a-initial-process-preflight.json')
for label in ('full-off','full-enforce','historical','fixes','f4','d7'):
    source=ROOT/label
    target=HERE/'stages'/label
    target.mkdir(parents=True,exist_ok=True)
    for name in ('command.json','exit.json','gate.json','nodes.jsonl','outcomes.json','process-preflight.json','pytest.log'):
        shutil.copyfile(source/name,target/name)
for name in ('migration.json','framework-check.log'):
    shutil.copyfile(ROOT/name,HERE/name)
for name in ('process-preflight.json','provenance.json','gate.json','archive-files.json'):
    shutil.copyfile(ROOT/'d4a-commit-7fb98d2'/name,HERE/('d4a-'+name))
old=HERE.parent/'f5-f6'
for name,digest in json.loads((old/'SHA256SUMS.json').read_bytes()).items():
    assert sha256((old/name).read_bytes()).hexdigest()==digest,(name,'Historical evidence changed')
for folder in (old,HERE):
    (folder/'.gitattributes').write_bytes(b'* -text\n')
manifest={p.relative_to(HERE).as_posix():sha256(p.read_bytes()).hexdigest() for p in sorted(HERE.rglob('*')) if p.is_file() and p.name!='SHA256SUMS.json' and '__pycache__' not in p.parts}
(HERE/'SHA256SUMS.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8')
print(json.dumps(dict(files=len(manifest),legacy_manifest_valid=True,manifest_sha256=sha256((HERE/'SHA256SUMS.json').read_bytes()).hexdigest()),indent=2))
