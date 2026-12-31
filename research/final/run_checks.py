"""Security checks of Layers 2 to 6 on the final build, one command. Usage: python research/final/run_checks.py --out <new folder>"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRODUCT_TREE = '5c6537acc2beb92ee5160aeead80ce44a6fa2cff'  # demo-layer0.15 (deviation F-D7)
PRODUCT = ['backend', 'frontend', 'agent_service', 'scripts']


def require_product():
    if subprocess.run(['git', 'diff', '--quiet', PRODUCT_TREE, '--', *PRODUCT], cwd=ROOT).returncode:
        sys.exit('STOP: this checkout is not demo-layer0.15.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    out = parser.parse_args().out.resolve()
    if ROOT in out.parents or out.exists():
        sys.exit('STOP: --out must be a new folder outside the repository.')
    require_product()
    out.mkdir(parents=True)
    # The Layer 5, 6 and 2 benches are frozen with their old build pins; only those pins are replaced, in memory.
    def pinned(folder, name):
        return ['-c', f"import sys; sys.path.insert(0, 'research/{folder}'); import report; report.{name} = '{PRODUCT_TREE}'; sys.argv[0] = 'report'; report.main()"]

    commands = {'l34': ['research/layer34/report.py'], 'l5': pinned('layer5', 'TAG_COMMIT'), 'l6-l2': pinned('layer6', 'PRODUCT_TREE')}
    result = {}
    for name, command in commands.items():
        print(f'\n=== {name}: several minutes without output ===', flush=True)
        result[name] = subprocess.run([sys.executable, *command, '--out', str(out / name)], cwd=ROOT).returncode
        if name == 'l34' and (out / 'l34/GATES.md').is_file():
            print('\n'.join(line[:75] for line in (out / 'l34/GATES.md').read_text(encoding='utf-8').splitlines()[2:8]))
    print('\n' + '\n'.join(f"{name}: {'PASS' if code == 0 else 'FAIL'}" for name, code in result.items()))
    sys.exit(any(result.values()))


if __name__ == '__main__':
    main()
