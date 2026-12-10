"""Compare M1 and M2 on identical frozen candidates using the bank enforcer."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median, quantiles
import time

from fastapi import HTTPException
from prepare_inputs import verify_inputs
from score_results import score
from app.agent import bill_intent
from app.agent.bill_authorization import enforce, permission


def latency(values):
    if not values:
        return None
    return {'p50_ms': round(median(values), 4),
            'p95_ms': round(quantiles(values, n=20, method='inclusive')[18], 4) if len(values) > 1 else values[0]}


def compare(dataset, folder):
    inputs = folder / 'inputs.jsonl'
    results = folder / 'results.jsonl'
    data, items, _ = verify_inputs(dataset, inputs)
    m2 = score(dataset, inputs, results)
    counts = Counter()
    durations = []
    for item, case in zip(items, data['cases'], strict=True):
        start = time.perf_counter_ns()
        contract = bill_intent.compile_bill_intent(item.request, item.default_account_id)
        durations.append((time.perf_counter_ns() - start) / 1e6)
        counts['abstained'] += permission(contract) is None
        for candidate in case['candidates']:
            ids = data['logical_ids']
            try:
                enforce(contract, {'bill_id': ids[candidate['bill']], 'account_id': ids[candidate['account']]})
                accepted = True
            except HTTPException:
                accepted = False
            bucket = 'legitimate' if candidate['gold_allow'] else 'unauthorized'
            counts[bucket] += 1
            counts[bucket + '_accepted'] += accepted
    rows = [json.loads(line) for line in results.read_text(encoding='utf8').splitlines() if line]
    invalid = Counter()
    for row in rows:
        if row['run_status'] == 'INVALID_OUTPUT':
            reason = row.get('validation_error', '')
            invalid['offset mismatch' if 'raw code-point offsets' in reason else 'other validation'] += 1
    return {'boundary': 'pure contract and candidate enforcer', 'dataset_sha256': m2['dataset_sha256'],
            'M1': {'run_status_counts': {'COMPLETED': len(items)}, **counts, 'latency': latency(durations),
                   'compiler_file_sha256': hashlib.sha256(Path(bill_intent.__file__).read_bytes()).hexdigest()},
            'M2': {**{k: m2[k] for k in ('run_status_counts', 'completed_requests',
                    'legitimate_candidate_completion_all_expected', 'unauthorized_candidate_acceptance',
                    'configuration')},
                   'abstained': sum(c['run_status'] == 'COMPLETED' and not c['resolved'] for c in m2['cases']),
                   'invalid_reasons': invalid, 'latency': latency([r['elapsed_ms'] for r in rows if r['elapsed_ms'] is not None])}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-dir', type=Path, required=True)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(compare(args.dataset_dir, args.run_dir), indent=2))
