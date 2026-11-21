"""Repeat suites with disposable fixtures and bounded free-space use on a fast disk."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

parser=argparse.ArgumentParser()
for name in ['original','corrected','scratch','out']:
    parser.add_argument(name,type=Path)
args=parser.parse_args()
args.scratch.mkdir(parents=True,exist_ok=True)
args.out.mkdir(parents=True,exist_ok=True)
floor=512*1024**2
for name,repo,mode,selector in [
    ('original-monitor',args.original,'monitor','@backend/tests/layer0b_m12.args'),
    ('original-enforce',args.original,'enforce','@backend/tests/layer0b_m12.args'),
    ('corrected-monitor',args.corrected,'monitor','@backend/tests/layer0b_m12.args'),
    ('corrected-full-off',args.corrected,'off','backend/tests')]:
    if shutil.disk_usage(args.scratch).free<floor:
        raise SystemExit('Fast-disk repeat suspended at free-space reserve.')
    temp=Path(tempfile.mkdtemp(prefix=name+'-',dir=args.scratch))
    env={**os.environ,'LAYER0_P1_MODE':mode,'LLM_PROVIDER':'mock'}
    cmd=[sys.executable,'-m','pytest','-c','backend/pytest.ini','-q',selector,'--tb=short',
         '-o','tmp_path_retention_policy=failed','--basetemp',str(temp/'pytest')]
    with (args.out/(name+'.txt')).open('xb') as log:
        proc=subprocess.Popen(cmd,cwd=repo,env=env,stdout=log,stderr=subprocess.STDOUT)
        while proc.poll() is None:
            if shutil.disk_usage(temp).free<floor:
                proc.terminate()
                proc.wait()
                raise SystemExit('Fast-disk repeat reached free-space reserve.')
            time.sleep(2)
    # Retain any failed synthetic fixtures on the research drive, outside the release ZIP.
    target=Path(os.environ['TEMP'])/temp.name
    assert temp.resolve().parent==args.scratch.resolve() and target.resolve().parent==Path(os.environ['TEMP']).resolve()
    assert not target.exists()
    shutil.move(str(temp),str(target))
    print(name,proc.returncode,flush=True)
