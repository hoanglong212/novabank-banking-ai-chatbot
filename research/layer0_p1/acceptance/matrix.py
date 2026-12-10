"""Run isolated bank arms, each using the same seeded synthetic scenarios."""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('panel',choices=['development','confirmation'])
parser.add_argument('backend',choices=['ollama','scripted'])
parser.add_argument('baseline',type=Path)
parser.add_argument('candidate',type=Path)
parser.add_argument('out',type=Path)
args = parser.parse_args()
for profile,route in [('D','stream'),('A','run'),('D','run'),('A','stream')]:
    for arm in (['context','monitor','enforce','off'] if route=='stream' else ['enforce','off','context','monitor']):
        repo=args.baseline if arm=='context' else args.candidate
        path=args.out/f'{args.panel}-{args.backend}-{arm}-{profile}-{route}.jsonl'
        subprocess.run([sys.executable,str(HERE/'measure.py'),'--panel',args.panel,'--mode',args.backend,
                        '--repo',str(repo),'--route',route,'--profile',profile,'--arm',arm,'--out',str(path)],check=True)
