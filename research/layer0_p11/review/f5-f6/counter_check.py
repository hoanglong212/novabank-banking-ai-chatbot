"""Compare the retained counter blocks directly with the frozen Git blob."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

REPO=Path(__file__).resolve().parents[4]
HERE=Path(__file__).parent
reference=json.loads((HERE.parent/'fix-d/counter-proof.json').read_bytes())
path=reference['path']
frozen=subprocess.check_output(['git','show',reference['freeze']+':'+path],cwd=REPO)
current=(REPO/path).read_bytes()
lines=frozen.splitlines(keepends=True)
blocks=[];sections={}
for name,section in reference['freeze_sections'].items():
    block=b''.join(lines[section['first_line']-1:section['last_line']])
    assert len(block)==section['bytes'] and sha256(block).hexdigest()==section['sha256']
    assert current.count(block)==1,(name,'counter block changed')
    first=current[:current.index(block)].count(b'\n')+1
    sections[name]=dict(first_line=first,last_line=first+len(block.splitlines())-1,bytes=len(block),sha256=sha256(block).hexdigest())
    blocks.append(block)
assert sha256(b''.join(blocks)).hexdigest()==reference['combined_sha256']
result=dict(reference=reference['freeze'],candidate='F5/F6 candidate based on c97ea838',path=path,reference_sections=reference['freeze_sections'],candidate_sections=sections,combined_sha256=reference['combined_sha256'],byte_identical=True,candidate_file_sha256=sha256(current).hexdigest(),method='Exact frozen Git blob bytes, including newlines, occur once each in the candidate.')
(HERE/'counter-proof.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print(json.dumps(result,indent=2))
