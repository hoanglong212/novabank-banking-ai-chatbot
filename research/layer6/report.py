"""Run the Layer 6 and Layer 2 gates and write a one-page table. Usage: python research/layer6/report.py --out <new folder>"""
import argparse
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRODUCT_TREE = 'd9c5bc02f7bc816fc81aee8d6d7ddbd0663b22c8'  # demo-layer0.12
PRODUCT = ['backend', 'frontend', 'agent_service', 'scripts']
GATES = {'q1': 'Q1 recorded', 'q2': 'Q2 no secrets', 'q3': 'Q3 tamper-evident', 'q4': 'Q4 traceable',
         'z1': 'Z1 replaced or marked', 'z2': 'Z2 frame holds', 'z3': 'Z3 fresh marker', 'control': 'Controls'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    out = parser.parse_args().out.resolve()
    if ROOT in out.parents or out.exists():
        parser.error('--out must be a new folder outside the repository')
    if subprocess.run(['git', 'diff', '--quiet', PRODUCT_TREE, '--', *PRODUCT], cwd=ROOT).returncode:
        parser.error('the product tree is not demo-layer0.12')
    out.mkdir(parents=True)
    totals, reported, code = {}, [0, 0], 0
    for layer in (6, 2):
        folder = ROOT / f'research/layer{layer}/tests'
        env = {k: v for k, v in os.environ.items() if k not in ('DB_PATH', 'LLM_PROVIDER', 'JWT_SECRET', 'AUDIT_HMAC_KEY')}
        env.update(ENV='lab', PYTHONPATH=os.pathsep.join(map(str, (ROOT, ROOT / 'backend', folder))))
        junit = out / f'junit-l{layer}.xml'
        with (out / f'pytest-l{layer}.log').open('w', encoding='utf-8') as log:
            code |= subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', str(folder), f'--junitxml={junit}'],
                                   cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        for case in ET.parse(junit).iter('testcase'):
            gate = re.match(r'test_([a-z]\d|control)', case.attrib['name'])[1]
            prop = {item.attrib['name']: item.attrib['value'] for item in case.findall('properties/property')}
            if 'reported' in prop:
                reported[0] += 1
                reported[1] += int(prop['reported']) > 0
                continue
            row = totals.setdefault(f'L{layer} {GATES[gate]}', [0, 0])
            row[0] += 1
            row[1] += any(case.find(kind) is not None for kind in ('failure', 'error', 'skipped'))
    lines = ['| Gate | Checks | Failed | Verdict |', '| --- | ---: | ---: | --- |']
    lines += [f"| {gate} | {n} | {bad} | {'FAIL' if bad else 'PASS'} |" for gate, (n, bad) in totals.items()]
    lines += ['', f'Reported, not gated: a code described without a keyword was stored in {reported[1]} of {reported[0]} places.']
    (out / 'GATES.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    sys.exit(code)


if __name__ == '__main__':
    main()
