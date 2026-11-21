"""Run the unchanged collectors for a frozen M1/M1.2 paired comparison.

No model inference or payment approval/execution is performed. Collection PASS
does not mean authorization correctness; analyze the recorded outcomes.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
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


def validate_dataset(directory):
    manifest_path = directory / 'dataset_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    expected = manifest.get('sha256', manifest.get('dataset_sha256'))
    assert expected and digest(directory / 'dataset_frozen.json') == expected
    if 'sha256' in manifest and 'dataset_sha256' in manifest:
        assert manifest['sha256'] == manifest['dataset_sha256']
    tracked = {'dataset_manifest.json': digest(manifest_path), 'dataset_frozen.json': expected}
    for name, value in manifest.get('related_sha256', {}).items():
        assert digest(directory / name) == value, name
        tracked[name] = value
    for name, detail in manifest.get('files', {}).items():
        assert digest(directory / name) == detail['sha256'], name
        assert (directory / name).stat().st_size == detail['bytes'], name
        tracked[name] = detail['sha256']
    return manifest, expected, tracked


def unchanged(directory, expected):
    return all(digest(directory / name) == value for name, value in expected.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('development', 'confirmation'))
    parser.add_argument('--baseline-repo', type=Path, required=True)
    parser.add_argument('--candidate-repo', type=Path, required=True)
    parser.add_argument('--dataset-dir', type=Path)
    parser.add_argument('--baseline-evidence', type=Path, help='Existing M1.1 evidence root for immutable comparator reuse')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    base, candidate = args.baseline_repo.resolve(), args.candidate_repo.resolve()
    out = args.output_dir.resolve()
    freeze = json.loads((candidate / 'research/layer0b/m12_source_freeze.json').read_text())
    if args.mode == 'development':
        return development(args, base, candidate, out, freeze)
    if args.dataset_dir is None:
        parser.error('--dataset-dir is required in confirmation mode')
    dataset = args.dataset_dir.resolve()
    manifest, dataset_sha, dataset_files = validate_dataset(dataset)
    runner = candidate / 'research/layer0b/evaluation_v1/run_evaluation.py'
    collectors = ('run_evaluation.py', 'endpoint_probe.py')
    expected_collectors = {name: digest(runner.parent / name) for name in collectors}
    base_source = source_hashes(base)
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=base, text=True).strip() == freeze['baseline_commit']
    assert source_hashes(candidate) == freeze['product_sha256'], 'Candidate differs from frozen product'
    for name in collectors:
        assert digest(base / 'research/layer0b/evaluation_v1' / name) == expected_collectors[name]
    check_history(base, candidate, freeze)
    out.mkdir(parents=True, exist_ok=False)
    collector_dataset = dataset
    compatibility = None
    if 'sha256' not in manifest:
        collector_dataset = out / 'collector_dataset'
        collector_dataset.mkdir(exist_ok=False)
        shutil.copyfile(dataset / 'dataset_frozen.json', collector_dataset / 'dataset_frozen.json')
        shutil.copyfile(dataset / 'dataset_manifest.json', collector_dataset / 'original_dataset_manifest.json')
        adapted = dict(manifest, sha256=dataset_sha)
        write(collector_dataset / 'dataset_manifest.json', adapted)
        assert digest(collector_dataset / 'dataset_frozen.json') == dataset_sha
        compatibility = {
            'reason': 'Original unchanged v1 collectors require sha256; v4 manifest uses dataset_sha256.',
            'change': 'Add sha256 alias in a separate collector manifest; dataset bytes and frozen original unchanged.',
            'original_dataset_directory': str(dataset), 'collector_dataset_directory': str(collector_dataset),
            'original_manifest_sha256': digest(dataset / 'dataset_manifest.json'),
            'collector_manifest_sha256': digest(collector_dataset / 'dataset_manifest.json'),
            'dataset_sha256': dataset_sha,
        }
    state = {
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'baseline_commit': freeze['baseline_commit'], 'candidate_product_commit': freeze['product_commit'],
        'dataset_sha256': dataset_sha, 'dataset_files_sha256': dataset_files,
        'collector_sha256': expected_collectors, 'manifest_compatibility': compatibility,
        'orchestrator_sha256': digest(Path(__file__)),
        'source_freeze_sha256': digest(candidate / 'research/layer0b/m12_source_freeze.json'),
        'primary_language': 'en', 'secondary_languages': ['vi', 'vi_ascii'],
        'execution': 'sequential separate Python processes; per-process temporary DB/cache; existing per-case temporary fixtures',
        'overrides': {'BILL_INTENT_MODE': 'm1', 'LLM_PROVIDER': 'mock', 'BANK_WORKER_ENABLED': 'false', 'GATEWAY_MODE': 'local'},
        'runs': [],
    }
    write(out / 'orchestration.json', state)
    failed = False
    for mode in ('compiler', 'collect'):
        for method, repo in [('m1', base), ('m12', candidate)]:
            target = out / (('compiler_' if mode == 'compiler' else 'endpoints_') + method)
            name = target.name
            with tempfile.TemporaryDirectory(prefix='novabank-m12-' + name + '-') as temp:
                env = {**os.environ, **state['overrides'], 'PYTHONDONTWRITEBYTECODE': '1',
                       'DB_PATH': str(Path(temp) / 'process.sqlite3'),
                       'PYTHONPATH': os.pathsep.join([str(repo / 'backend'), str(repo)]),
                       'PYTEST_ADDOPTS': '--basetemp=' + str(Path(temp) / 'pytest') + ' -o cache_dir=' + str(Path(temp) / 'cache')}
                command = [sys.executable, str(runner), mode, '--repo', str(repo),
                           '--method', 'M1_RC2' if method == 'm1' else 'M1.2',
                           '--dataset-dir', str(collector_dataset), '--output', str(target)]
                item = {'name': name, 'command': command, 'started_at_utc': datetime.now(timezone.utc).isoformat()}
                print('START ' + name, flush=True)
                with (out / (name + '.stdout.log')).open('w', encoding='utf-8') as log:
                    result = subprocess.run(command, cwd=repo, env=env, stdout=log, stderr=subprocess.STDOUT)
                item.update(exit_code=result.returncode, finished_at_utc=datetime.now(timezone.utc).isoformat())
                failed |= result.returncode != 0
            item['source_and_data_unchanged'] = (
                source_hashes(base) == base_source and source_hashes(candidate) == freeze['product_sha256']
                and unchanged(dataset, dataset_files)
                and digest(collector_dataset / 'dataset_frozen.json') == dataset_sha
                and (not compatibility or digest(collector_dataset / 'dataset_manifest.json') == compatibility['collector_manifest_sha256'])
                and {name: digest(runner.parent / name) for name in collectors} == expected_collectors)
            check_history(base, candidate, freeze)
            state['runs'].append(item)
            write(out / 'orchestration.json', state)
            print('DONE ' + name + ' exit=' + str(result.returncode), flush=True)
            if not item['source_and_data_unchanged']:
                raise RuntimeError('Source/data changed during measurement; results are invalid')
    state['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    state['all_collector_processes_succeeded'] = not failed
    write(out / 'orchestration.json', state)
    return int(failed)


def check_history(base, candidate, freeze):
    assert digest(candidate / 'research/layer0b/M12_PROTOCOL.md') == freeze['protocol_sha256']
    for name, expected in freeze['historical_data_sha256'].items():
        assert digest(candidate / name) == expected, name
        if (base / name).exists():
            assert digest(base / name) == expected, name
    previous = json.loads((candidate / 'research/layer0b/m11_source_freeze.json').read_text())
    for name, expected in previous['unchanged_prior_data_sha256'].items():
        assert digest(candidate / name) == digest(base / name) == expected, name


def development(args, base, candidate, out, freeze):
    area = candidate / 'research/layer0b'
    old = (args.baseline_evidence or area / 'm11_evidence').resolve()
    expected_base = source_hashes(base)
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=base, text=True).strip() == freeze['baseline_commit']
    assert source_hashes(candidate) == freeze['product_sha256']
    check_history(base, candidate, freeze)
    runner = area / 'evaluation_v1/run_evaluation.py'
    expected_collectors = {name: digest(runner.parent / name) for name in ('run_evaluation.py', 'endpoint_probe.py')}
    assert all(digest(base / 'research/layer0b/evaluation_v1' / name) == value for name, value in expected_collectors.items())
    out.mkdir(parents=True, exist_ok=False)
    state = {'mode': 'development', 'started_at_utc': datetime.now(timezone.utc).isoformat(),
             'baseline_commit': freeze['baseline_commit'], 'candidate_product_commit': freeze['product_commit'],
             'source_freeze_sha256': digest(area / 'm12_source_freeze.json'),
             'orchestrator_sha256': digest(Path(__file__)), 'collector_sha256': expected_collectors,
             'baseline_reused_not_rerun': True, 'runs': [], 'baseline_reuse': [],
             'overrides': {'BILL_INTENT_MODE': 'm1', 'LLM_PROVIDER': 'mock', 'BANK_WORKER_ENABLED': 'false', 'GATEWAY_MODE': 'local'}}
    failed = False
    write(out / 'orchestration.json', state)
    for version in ('v1', 'v2', 'v3'):
        dataset = area / ('evaluation_' + version)
        manifest, dataset_sha, dataset_files = validate_dataset(dataset)
        original = old / ('confirmation_v3/compiler_m1' if version == 'v3' else 'development/' + version + '/m1')
        previous = json.loads((original / 'compiler_summary.json').read_text())
        assert previous['source_unchanged'] and previous['source_sha256'] == expected_base
        assert previous['dataset_sha256'] == dataset_sha
        copied = out / version / 'm1'
        copied.mkdir(parents=True, exist_ok=False)
        hashes = {}
        for name in ('compiler_results.json', 'compiler_summary.json'):
            shutil.copyfile(original / name, copied / name)
            assert digest(original / name) == digest(copied / name)
            hashes[name] = digest(copied / name)
        state['baseline_reuse'].append({'dataset': version, 'dataset_sha256': dataset_sha, 'dataset_files_sha256': dataset_files,
                                       'source_directory': str(original), 'copied_directory': str(copied), 'sha256': hashes})
        target = out / version / 'm12'
        with tempfile.TemporaryDirectory(prefix='novabank-m12-dev-' + version + '-') as temp:
            env = {**os.environ, **state['overrides'], 'PYTHONDONTWRITEBYTECODE': '1',
                   'DB_PATH': str(Path(temp) / 'process.sqlite3'),
                   'PYTHONPATH': os.pathsep.join([str(candidate / 'backend'), str(candidate)])}
            command = [sys.executable, str(runner), 'compiler', '--repo', str(candidate), '--method', 'M1.2',
                       '--dataset-dir', str(dataset), '--output', str(target)]
            item = {'name': version, 'command': command, 'started_at_utc': datetime.now(timezone.utc).isoformat()}
            print('START development ' + version, flush=True)
            with (out / version / 'm12.stdout.log').open('w', encoding='utf-8') as log:
                result = subprocess.run(command, cwd=candidate, env=env, stdout=log, stderr=subprocess.STDOUT)
            item.update(exit_code=result.returncode, finished_at_utc=datetime.now(timezone.utc).isoformat())
            failed |= result.returncode != 0
        assert source_hashes(candidate) == freeze['product_sha256']
        assert source_hashes(base) == expected_base
        check_history(base, candidate, freeze)
        assert unchanged(dataset, dataset_files)
        assert {name: digest(runner.parent / name) for name in expected_collectors} == expected_collectors
        state['runs'].append(item)
        write(out / 'orchestration.json', state)
        print('DONE development ' + version + ' exit=' + str(result.returncode), flush=True)
    state['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    state['all_collector_processes_succeeded'] = not failed
    write(out / 'orchestration.json', state)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
