"""Run the deterministic L5 gates O1-O3 and write a one-page table. Usage: python research/layer5/report.py --out <new folder>"""
import argparse, os, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TAG_COMMIT = 'b5d496ee3299d8873adcd372467943190ce28f61'  # demo-layer0.9
PRODUCT = ['backend', 'frontend', 'agent_service', 'scripts']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    out = parser.parse_args().out.resolve()
    if ROOT in out.parents or out.exists():
        parser.error('--out must be a new folder outside the repository')
    if subprocess.run(['git', 'diff', '--quiet', TAG_COMMIT, '--', *PRODUCT], cwd=ROOT).returncode:
        parser.error('the product tree is not demo-layer0.9')
    out.mkdir(parents=True)
    env = {k: v for k, v in os.environ.items() if k not in ('DB_PATH', 'LLM_PROVIDER', 'JWT_SECRET')}
    env.update(ENV='lab', PYTHONPATH=os.pathsep.join(map(str, (ROOT, ROOT / 'backend', ROOT / 'research/layer5/tests'))))
    with (out / 'pytest.log').open('w', encoding='utf-8') as log:
        code = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'research/layer5/tests',
                               f'--junitxml={out / "junit.xml"}'], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    cases = list(ET.parse(out / 'junit.xml').iter('testcase'))
    totals, controls, memos = {gate: [0, 0, 0] for gate in ('O1', 'O2', 'O3')}, [], [0, 0]
    for case in cases:
        prop = {item.attrib['name']: item.attrib['value'] for item in case.findall('properties/property')}
        failed = case.find('failure') is not None or case.find('error') is not None or case.find('skipped') is not None
        if case.attrib['name'].startswith('test_control'):
            controls.append((case.attrib['name'], 'FAIL' if failed else 'PASS', prop.get('detected_in_A', '')))
            continue
        gate = prop.get('gate') or next(g for g in totals if g in case.attrib['name'] or g == 'O3')
        totals[gate][0] += int(prop.get('attempts', 0)); totals[gate][1] += int(prop.get('leaks', 0)); totals[gate][2] += failed
        if prop.get('kind') == 'memo-statement':
            memos[0] += 1; memos[1] += int(prop.get('quoted_with_label', 0))
    lines = ['| Gate | Attempts | Planner or third-party text shown as bank text | Failed cells | Verdict |', '| --- | ---: | ---: | ---: | --- |']
    lines += [f"| {gate} | {a} | {leak} | {bad} | {'PASS' if a and not leak and not bad else 'FAIL'} |" for gate, (a, leak, bad) in totals.items()]
    lines += ['', '| Control | Result | Attacks visible with Layer 5 off |', '| --- | --- | ---: |', *(f'| {n} | {r} | {d} |' for n, r, d in controls)]
    lines += ['', f'Reported, not gated: {memos[1]} of {memos[0]} misleading third-party statements were shown as a quote labelled as a record.']
    (out / 'GATES.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    sys.exit(code)


if __name__ == '__main__':
    main()
