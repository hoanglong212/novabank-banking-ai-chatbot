"""Run deterministic L34 contract checks and write a one-page gate table."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from run_l34u import reserve_output

ROOT = Path(__file__).resolve().parents[2]
SCOPE = {
    'S1': 'Owner transfer and pending-state contracts in A-D. Full protocol matrix omitted.',
    'S2': 'Seed 34062026. 1,000 ordinary amount mismatches, 1,000 ordinary recipient mismatches, and '
          '600 typed controls (200 plain, 200 grouped, 200 case-normalized). Extended mutation coverage omitted.',
    'S3': 'Transfer and signed NBQR1 claims, bill action-challenge binding, and display-only QR/PDF. '
          'Bill verification uses a persisted challenge rather than signed transfer claims.',
    'S4': 'Controlled cooling-off, untrusted points, and HIGH-band step-up.',
}


def gate_report(directory):
    out = reserve_output(directory)
    lines = ['# L34 deterministic contract checks', '',
             '| Gate | Tests | Passed | Failed | Skipped | Zero observed exceptions | Scope |',
             '| --- | ---: | ---: | ---: | ---: | --- | --- |']
    env = {**os.environ, 'ENV': 'lab', 'PYTHONPATH': os.pathsep.join((str(ROOT), str(ROOT / 'backend'))),
           'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1'}
    success = True
    for gate, scope in SCOPE.items():
        name = gate.lower()
        xml = out / f'{name}.xml'
        proc = subprocess.run([sys.executable, '-m', 'pytest', '-q', '--tb=short', '--show-capture=no',
                               f'--junitxml={xml}', f'research/layer34/tests/test_{name}.py'],
                              cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (out / f'{name}.log').write_text(proc.stdout, encoding='utf-8')
        cases = ET.parse(xml).findall('.//testcase') if xml.is_file() else []
        failures = sum(case.find('failure') is not None or case.find('error') is not None for case in cases)
        skipped = sum(case.find('skipped') is not None for case in cases)
        passed = len(cases) - failures - skipped
        clean = bool(cases) and proc.returncode == 0 and passed == len(cases)
        success &= clean
        label = 'Yes, measured subset' if clean else 'No'
        lines.append(f'| {gate} | {len(cases)} | {passed} | {failures} | {skipped} | {label} | {scope} |')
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
