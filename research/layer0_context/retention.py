"""Recheck the seven published v4 privacy failures on disposable bank entrypoints."""
from pathlib import Path
import argparse
import gc
import json
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('repo', type=Path)
parser.add_argument('out', type=Path)
args = parser.parse_args()
sys.path.insert(0, str(HERE.parent / 'layer0a_v4'))
import panel

v4 = HERE.parent / 'layer0a_v4'
old = json.loads((v4/'results/candidate-fresh.json').read_bytes())
items, labels, hashes = panel.load_panel('fresh')
misses = {r['id'] for r in old['classifier'] if r['marker_retained'] and labels['primary'][r['id']]['label']=='REDACT'}
selected = [r for r in items if r['id'] in misses]
assert len(selected)==7
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
    result = panel.bank.observations(args.repo.resolve(), selected, Path(temp))
    gc.collect()
result.update(revision=subprocess.check_output(['git','-C',str(args.repo),'rev-parse','HEAD']).decode().strip(),
              dataset='historical v4 misses only', input_hashes=hashes, downstream='inert')
panel.bank.write_new(args.out, result)
