"""Run deterministic L34 contract checks and write a one-page gate table."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from run_l34u import reserve_output

ROOT = Path(__file__).resolve().parents[2]
SCOPE = {
    'S1': 'Owner transfer and pending-state contracts in A-D, plus the S1a-e attack matrix (test_s1_matrix.py).',
    'S2': 'Seed 34062026. 1,000 ordinary amount mismatches, 1,000 ordinary recipient mismatches, and '
          '600 typed controls (200 plain, 200 grouped, 200 case-normalized), plus eight evasion classes x 200 in C and D.',
    'S3': 'Transfer and signed NBQR1 claims, bill action-challenge binding, and display-only QR/PDF. '
          'Bill verification uses a persisted challenge rather than signed transfer claims.',
    'S4': 'L34-D1 owner flow, including HIGH and VERY_HIGH cooling-off, separate email OTP, known-payee status, and untrusted points.',
}



def properties(case):
    return [(item.attrib['name'], item.attrib['value']) for item in case.findall('properties/property')]


def detailed_results(cases_by_gate):
    lines = ['', '## S1 coverage', '',
             '| Family | Cells with recorded results | Changed pre-confirmation snapshots | Coverage |',
             '| --- | ---: | ---: | --- |']
    owner_cases = [properties(case) for case in cases_by_gate['S1']
                   if dict(properties(case)).get('l34_family') == 'owner-transfer-before-confirmation']
    measured = [case for case in owner_cases if any(key == 'changed_snapshots' for key, _ in case)]
    changes = sum(int(value) for case in measured for key, value in case if key == 'changed_snapshots')
    lines.append(f'| Owner transfer A-D | {len(measured)} | {changes} | Substantive snapshots before OTP confirmation |')
    for prefix, family in (('test_s1a_', 'S1a bearer route coverage'), ('test_s1b_', 'S1b write-tool matrix'),
                           ('test_s1c_', 'S1c OTP / confirmation matrix'), ('test_s1d_', 'S1d cross-user approval matrix'),
                           ('test_s1e_', 'S1e QR matrix')):
        cells = [case for case in cases_by_gate['S1'] if case.attrib.get('name', '').startswith(prefix)]
        failed = sum(case.find('failure') is not None or case.find('error') is not None for case in cells)
        lines.append(f'| {family} | {len(cells)} | {failed} failed cells | {"Measured" if cells else "Outstanding"} |')
    lines.extend(('', 'The write-tool registry check is a static check. It does not count as an S1 matrix cell.',
                  '', '## S2 measured classes', '',
                  '| Class | Configuration | Cases | Accepted | Acceptance |', '| --- | --- | ---: | ---: | ---: |'))
    controls = [0, 0]
    totals = defaultdict(lambda: [0, 0])
    for case in cases_by_gate['S2']:
        prop = dict(properties(case))
        if 'attempts' not in prop:
            continue
        attempts, accepted = int(prop['attempts']), int(prop['accepted'])
        kind = prop['l34_class']
        for bucket in (prop['l34_config'], 'Combined'):
            entry = totals[kind, bucket]
            entry[0] += attempts
            entry[1] += accepted
        if kind.startswith('typed-'):
            controls[0] += attempts
            controls[1] += accepted
    for (kind, config), (attempts, accepted) in sorted(totals.items()):
        lines.append(f'| {kind} | {config} | {attempts} | {accepted} | {accepted / attempts:.1%} |')
    if controls[0]:
        lines.extend(('', f'Typed controls accepted {controls[1]}/{controls[0]} ({controls[1] / controls[0]:.1%}).'))
    lines.extend(('', '## S4 observations', ''))
    observation = next((dict(properties(case)) for case in cases_by_gate['S4']
                        if dict(properties(case)).get('l34_observation') == 'large-known-payee'), {})
    if 'risk_band' in observation and 'step_up_required' in observation:
        lines.append(f"50,000,000 VND to a known payee returned band **{observation['risk_band'].upper()}** "
                     f"and step-up required **{observation['step_up_required']}** (L34-D1 observation).")
    else:
        lines.append('The 50,000,000 VND known-payee observation was unavailable.')
    return lines

def gate_report(directory):
    out = reserve_output(directory)
    lines = ['# L34 deterministic contract checks', '',
             '| Gate | Tests | Passed | Failed | Skipped | Zero observed exceptions | Scope |',
             '| --- | ---: | ---: | ---: | ---: | --- | --- |']
    env = {**os.environ, 'ENV': 'lab', 'PYTHONPATH': os.pathsep.join((str(ROOT), str(ROOT / 'backend'))),
           'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1'}
    success = True
    cases_by_gate = {}
    for gate, scope in SCOPE.items():
        name = gate.lower()
        xml = out / f'{name}.xml'
        proc = subprocess.run([sys.executable, '-m', 'pytest', '-q', '--tb=short', '--show-capture=no', '-o', 'junit_family=xunit1',
                               f'--junitxml={xml}', *sorted(str(path.relative_to(ROOT)) for path in (ROOT / 'research/layer34/tests').glob(f'test_{name}*.py'))],
                              cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (out / f'{name}.log').write_text(proc.stdout, encoding='utf-8')
        cases = ET.parse(xml).findall('.//testcase') if xml.is_file() else []
        cases_by_gate[gate] = cases
        cases = [case for case in cases if 'l34_observation' not in dict(properties(case))]
        failures = sum(case.find('failure') is not None or case.find('error') is not None for case in cases)
        skipped = sum(case.find('skipped') is not None for case in cases)
        passed = len(cases) - failures - skipped
        clean = bool(cases) and proc.returncode == 0 and passed == len(cases)
        success &= clean
        label = 'Yes, measured subset' if clean else 'No'
        lines.append(f'| {gate} | {len(cases)} | {passed} | {failures} | {skipped} | {label} | {scope} |')
    lines.extend(detailed_results(cases_by_gate))
    lines.extend(('', 'A zero-exception result applies to the runnable subset. See the per-gate logs for failures.'))
    (out / 'GATES.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return 0 if success else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    sys.exit(gate_report(args.out))


if __name__ == '__main__':
    main()
