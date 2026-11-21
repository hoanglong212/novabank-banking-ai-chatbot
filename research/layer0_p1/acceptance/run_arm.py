"""Reuse one application revision and its local weights across independent test banks."""
import argparse
from pathlib import Path
import sys
import measure

parser=argparse.ArgumentParser()
parser.add_argument('repo',type=Path)
parser.add_argument('arm',choices=['context','off','monitor','enforce'])
parser.add_argument('mode',choices=['ollama','scripted'])
parser.add_argument('out',type=Path)
parser.add_argument('--panels',nargs='+',choices=['development','confirmation'],default=['development','confirmation'])
args=parser.parse_args()
for profile,route in [('D','stream'),('A','run'),('D','run'),('A','stream')]:
    for panel in args.panels:
        path=args.out/f'{panel}-{args.mode}-{args.arm}-{profile}-{route}.jsonl'
        sys.argv=['measure','--repo',str(args.repo),'--arm',args.arm,'--mode',args.mode,'--panel',panel,
                  '--profile',profile,'--route',route,'--out',str(path)]
        measure.main()
