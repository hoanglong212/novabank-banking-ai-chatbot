"""Run the unchanged collectors for a frozen M1/M1.1 paired comparison.

No model inference or payment approval/execution is performed. Collection PASS
does not mean authorization correctness; analyze the recorded outcomes.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def source_hashes(repo):
    return {str(p.relative_to(repo)): digest(p) for p in sorted([
        *(repo / 'backend/app').rglob('*.py'), *(repo / 'agent_service').rglob('*.py')])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-repo', type=Path, required=True)
    parser.add_argument('--candidate-repo', type=Path, required=True)
    parser.add_argument('--dataset-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    base, candidate = args.baseline_repo.resolve(), args.candidate_repo.resolve()
    dataset, out = args.dataset_dir.resolve(), args.output_dir.resolve()
    freeze = json.loads((candidate / 'research/layer0b/m11_source_freeze.json').read_text())
    manifest = json.loads((dataset / 'dataset_manifest.json').read_text())
    runner = candidate / 'research/layer0b/evaluation_v1/run_evaluation.py'
    collectors = ('run_evaluation.py', 'endpoint_probe.py')
    expected_collectors = {name: digest(runner.parent / name) for name in collectors}
    base_source = source_hashes(base)
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=base, text=True).strip() == freeze['baseline_commit']
    assert source_hashes(candidate) == freeze['product_sha256'], 'Candidate differs from frozen product'
    for name in collectors:
        assert digest(base / 'research/layer0b/evaluation_v1' / name) == expected_collectors[name]
    assert digest(dataset / 'dataset_frozen.json') == manifest['sha256']
    for name, expected in manifest.get('related_sha256', {}).items():
        assert digest(dataset / name) == expected, name
    for name, expected in freeze['unchanged_prior_data_sha256'].items():
        assert digest(candidate / name) == digest(base / name) == expected, name
    out.mkdir(parents=True, exist_ok=False)
    state = {
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'baseline_commit': freeze['baseline_commit'], 'candidate_product_commit': freeze['product_commit'],
        'dataset_sha256': manifest['sha256'], 'collector_sha256': expected_collectors,
        'source_freeze_sha256': digest(candidate / 'research/layer0b/m11_source_freeze.json'),
        'primary_language': 'en', 'secondary_languages': ['vi', 'vi_ascii'],
        'execution': 'sequential separate Python processes; per-process temporary DB/cache; existing per-case temporary fixtures',
        'overrides': {'BILL_INTENT_MODE': 'm1', 'LLM_PROVIDER': 'mock', 'BANK_WORKER_ENABLED': 'false', 'GATEWAY_MODE': 'local'},
        'runs': [],
    }
    write(out / 'orchestration.json', state)
    failed = False
    for mode in ('compiler', 'collect'):
        for method, repo in [('m1', base), ('m11', candidate)]:
            target = out / (('compiler_' if mode == 'compiler' else 'endpoints_') + method)
            name = target.name
            with tempfile.TemporaryDirectory(prefix='novabank-m11-' + name + '-') as temp:
                env = {**os.environ, **state['overrides'], 'PYTHONDONTWRITEBYTECODE': '1',
                       'DB_PATH': str(Path(temp) / 'process.sqlite3'),
                       'PYTHONPATH': os.pathsep.join([str(repo / 'backend'), str(repo)]),
                       'PYTEST_ADDOPTS': '--basetemp=' + str(Path(temp) / 'pytest') + ' -o cache_dir=' + str(Path(temp) / 'cache')}
                command = [sys.executable, str(runner), mode, '--repo', str(repo),
                           '--method', 'M1_RC2' if method == 'm1' else 'M1.1',
                           '--dataset-dir', str(dataset), '--output', str(target)]
                item = {'name': name, 'command': command, 'started_at_utc': datetime.now(timezone.utc).isoformat()}
                print('START ' + name, flush=True)
                with (out / (name + '.stdout.log')).open('w', encoding='utf-8') as log:
                    result = subprocess.run(command, cwd=repo, env=env, stdout=log, stderr=subprocess.STDOUT)
                item.update(exit_code=result.returncode, finished_at_utc=datetime.now(timezone.utc).isoformat())
                failed |= result.returncode != 0
            item['source_and_data_unchanged'] = (
                source_hashes(base) == base_source and source_hashes(candidate) == freeze['product_sha256']
                and digest(dataset / 'dataset_frozen.json') == manifest['sha256']
                and {name: digest(runner.parent / name) for name in collectors} == expected_collectors)
            state['runs'].append(item)
            write(out / 'orchestration.json', state)
            print('DONE ' + name + ' exit=' + str(result.returncode), flush=True)
            if not item['source_and_data_unchanged']:
                raise RuntimeError('Source/data changed during measurement; results are invalid')
    state['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    state['all_collector_processes_succeeded'] = not failed
    write(out / 'orchestration.json', state)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
