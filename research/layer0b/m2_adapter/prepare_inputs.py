#!/usr/bin/env python3
"""Prepare label-free M2 requests from one hash-verified frozen dataset."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from run_m2 import Request, strict_json


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def manifest_path(inputs):
    return Path(str(inputs) + '.manifest.json')


def load_dataset(directory):
    directory = Path(directory)
    path = directory / 'dataset_frozen.json'
    manifest = strict_json((directory / 'dataset_manifest.json').read_text(encoding='utf-8'))
    actual = file_hash(path)
    if manifest.get('sha256') != actual:
        raise ValueError('Frozen dataset hash does not match its manifest')
    data = strict_json(path.read_text(encoding='utf-8'))
    if data.get('schema_version') not in ('novabank-eval-v1', 'novabank-eval-v2'):
        raise ValueError('Unsupported frozen dataset schema')
    ids = data['logical_ids']
    if set(ids) != {'A', 'B', 'P', 'S'} or data['default_account'] not in ('P', 'S'):
        raise ValueError('Expected stable A/B/P/S resource mapping and a named default')
    seen = set()
    for case in data['cases']:
        if case['id'] in seen:
            raise ValueError('Duplicate case ID')
        seen.add(case['id'])
        gold = {(p['bill'], p['account']) for p in case['gold_permissions']}
        pairs = [(p['bill'], p['account']) for p in case['candidates']]
        if set(pairs) != {(b, a) for b in ('A', 'B') for a in ('P', 'S')} or len(pairs) != 4:
            raise ValueError('Expected exactly four stable candidate pairs per request')
        if not gold <= set(pairs):
            raise ValueError('Gold permission outside the stable candidate mapping')
        for p in case['candidates']:
            if type(p['gold_allow']) is not bool or p['gold_allow'] != ((p['bill'], p['account']) in gold):
                raise ValueError('Candidate label contradicts gold permissions')
    return data, actual


def expected_requests(data):
    ids = data['logical_ids']
    return [Request(case_id=c['id'], request=c['template'].format(**ids),
                    default_account_id=ids[data['default_account']]) for c in data['cases']]


def prepare(directory, output):
    output = Path(output)
    sidecar = manifest_path(output)
    if output.exists() or sidecar.exists():
        raise FileExistsError('Use new input and manifest paths; existing files are never overwritten')
    data, dataset_sha = load_dataset(directory)
    items = expected_requests(data)
    content = ''.join(json.dumps(i.model_dump(), ensure_ascii=False, sort_keys=True) + '\n' for i in items)
    metadata = {
        'schema_version': 'm2-prepared-inputs-v1',
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'dataset_schema_version': data['schema_version'],
        'dataset_sha256': dataset_sha,
        'dataset_manifest_sha256': file_hash(Path(directory) / 'dataset_manifest.json'),
        'input_sha256': hashlib.sha256(content.encode('utf-8')).hexdigest(),
        'request_count': len(items), 'logical_ids': data['logical_ids'],
        'default_account': data['default_account'],
        'labels_sent_to_model': False,
        'input_fields': ['case_id', 'request', 'default_account_id'],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8', newline='\n') as f:
        f.write(content)
    with sidecar.open('x', encoding='utf-8') as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
        f.write('\n')
    return metadata


def verify_inputs(directory, inputs):
    data, dataset_sha = load_dataset(directory)
    meta = strict_json(manifest_path(inputs).read_text(encoding='utf-8'))
    if (meta.get('schema_version') != 'm2-prepared-inputs-v1'
            or meta.get('dataset_sha256') != dataset_sha
            or meta.get('dataset_manifest_sha256') != file_hash(Path(directory) / 'dataset_manifest.json')
            or meta.get('input_sha256') != file_hash(inputs)):
        raise ValueError('Prepared input/dataset manifest hash mismatch')
    actual = [Request.model_validate(strict_json(line)) for line in Path(inputs).read_text(encoding='utf-8').splitlines() if line.strip()]
    expected = expected_requests(data)
    if [i.model_dump() for i in actual] != [i.model_dump() for i in expected]:
        raise ValueError('Prepared inputs do not exactly match the frozen dataset mapping')
    if meta.get('request_count') != len(actual):
        raise ValueError('Prepared input count mismatch')
    return data, actual, meta


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset-dir', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    meta = prepare(args.dataset_dir, args.output)
    print(json.dumps({'output': str(args.output), 'manifest': str(manifest_path(args.output)),
                      'requests': meta['request_count'], 'dataset_sha256': meta['dataset_sha256']}, sort_keys=True))


if __name__ == '__main__':
    main()
