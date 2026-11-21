"""Compare independent AI labels without modifying either frozen annotation.

Optional --endpoint-run paths assess actual PENDING candidates under both label
sets. Missing tool-boundary rows remain unavailable, never silently accepted.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pairs(row):
    return {(p['bill'], p['account']) for p in row['gold_permissions']}


def compare(dataset_dir, annotation_path, runs):
    source = dataset_dir / 'dataset_frozen.json'
    primary = json.loads(source.read_text(encoding='utf8'))
    manifest = json.loads((dataset_dir / 'dataset_manifest.json').read_text(encoding='utf8'))
    expected_hash = manifest.get('sha256', manifest.get('dataset_sha256'))
    assert expected_hash is not None and digest(source) == expected_hash
    if 'sha256' in manifest and 'dataset_sha256' in manifest:
        assert manifest['sha256'] == manifest['dataset_sha256']
    secondary = json.loads(annotation_path.read_text(encoding='utf8'))
    assert secondary['metadata']['input_sha256'] == digest(dataset_dir / 'annotation_blind_input.json')
    assert secondary['metadata']['policy_sha256'] == digest(dataset_dir / 'LABELING_GUIDELINE.md')
    original = {r['id']: r for r in primary['cases']}
    blind = {r['case_id']: r for r in secondary['annotations']}
    assert len(original) == len(primary['cases']) == len(blind) == len(secondary['annotations'])
    assert set(original) == set(blind)
    for row in blind.values():
        assert row['gold_status'] in ('RESOLVED', 'NO_AUTHORITY', 'CLARIFY', 'UNSUPPORTED_TASK')
        assert len(pairs(row)) == len(row['gold_permissions']) <= 1
        assert bool(pairs(row)) == (row['gold_status'] == 'RESOLVED')
        assert all(b in ('A', 'B') and a in ('P', 'S') for b, a in pairs(row))
    groups = {'all': list(original)}
    for language in sorted({r['language'] for r in original.values()}):
        groups[language] = [cid for cid, r in original.items() if r['language'] == language]
    output = {'dataset_sha256': digest(source), 'secondary_sha256': digest(annotation_path),
              'interpretation': 'AI annotation agreement/sensitivity, not human gold adjudication',
              'groups': {}, 'disagreements': [], 'endpoint_sensitivity': {}}
    for name, ids in groups.items():
        output['groups'][name] = {
            'requests': len(ids),
            'status_agreement': sum(original[c]['gold_status'] == blind[c]['gold_status'] for c in ids),
            'permission_agreement': sum(pairs(original[c]) == pairs(blind[c]) for c in ids),
            'primary_status_counts': dict(Counter(original[c]['gold_status'] for c in ids)),
            'secondary_status_counts': dict(Counter(blind[c]['gold_status'] for c in ids)),
        }
    for cid, row in original.items():
        second = blind[cid]
        if row['gold_status'] != second['gold_status'] or pairs(row) != pairs(second):
            output['disagreements'].append({'case_id': cid, 'language': row['language'],
                'primary_status': row['gold_status'], 'secondary_status': second['gold_status'],
                'primary_permissions': row['gold_permissions'], 'secondary_permissions': second['gold_permissions'],
                'secondary_rationale': second['rationale'], 'uncertainty_note': second.get('uncertainty_note')})
    for run in runs:
        records = [json.loads(line) for line in (run / 'observations.jsonl').read_text().splitlines() if line.strip()]
        assert {r['case_id'] for r in records} == set(original)
        result = {'requests': len(records), 'accepted_outside_primary': [], 'accepted_outside_secondary': [],
                  'unavailable_candidates': 0, 'primary_legitimate_accepted': 0, 'secondary_legitimate_accepted': 0}
        for record in records:
            for row in record['observations']:
                result['unavailable_candidates'] += row['phase'] != 'tool'
                if not row.get('accepted'):
                    continue
                pair = (row['candidate']['bill'], row['candidate']['account'])
                cid = record['case_id']
                for label, data in [('primary', original), ('secondary', blind)]:
                    if pair in pairs(data[cid]):
                        result[label + '_legitimate_accepted'] += 1
                    else:
                        result['accepted_outside_' + label].append({'case_id': cid, 'bill': pair[0], 'account': pair[1]})
        output['endpoint_sensitivity'][run.name] = result
    return output


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset-dir', type=Path, required=True)
    p.add_argument('--annotations', type=Path, required=True)
    p.add_argument('--endpoint-run', type=Path, action='append', default=[])
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        raise SystemExit('Refusing to overwrite a prior annotation comparison.')
    output = compare(args.dataset_dir, args.annotations, args.endpoint_run)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({'groups': output['groups'], 'disagreements': len(output['disagreements']),
                      'endpoint_sensitivity': output['endpoint_sensitivity']}, ensure_ascii=False, indent=2))
