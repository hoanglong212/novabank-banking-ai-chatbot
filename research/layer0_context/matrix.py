"""Run one measurement mode, alternating revision order between route/profile pairs."""
import argparse
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('mode', choices=['scripted','ollama'])
parser.add_argument('baseline', type=Path)
parser.add_argument('candidate', type=Path)
parser.add_argument('out', type=Path)
args = parser.parse_args()
for i, (profile, route) in enumerate([('D','stream'),('D','run'),('A','stream'),('A','run')]):
    arms = [('baseline', args.baseline), ('candidate', args.candidate)]
    for label, repo in (arms if i % 2 == 0 else arms[::-1]):
        dst = args.out / f'{args.mode}-{label}-{profile}-{route}.jsonl'
        subprocess.run([sys.executable, str(HERE / 'measure.py'), '--repo', str(repo),
                        '--out', str(dst), '--mode', args.mode, '--profile', profile, '--route', route], check=True)
