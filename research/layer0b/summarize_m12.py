"""Validate frozen evidence and summarize M1/M1.2 paired candidate outcomes.

English is primary. Other language strata are kept separate. The data are
constructed, correlated policy cases, not independent population samples.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

from fastapi import HTTPException


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(repo):
    return {str(p.relative_to(repo)): digest(p) for p in sorted([
        *(repo / 'backend/app').rglob('*.py'), *(repo / 'agent_service').rglob('*.py')])}


def rate(n, d):
    return {'numerator': n, 'denominator': d, 'rate': n / d if d else None}


def keyed(items, field):
    result = {item[field]: item for item in items}
    assert len(result) == len(items), 'Duplicate ' + field
    return result


def load_dataset(path):
    data, manifest = read(path / 'dataset_frozen.json'), read(path / 'dataset_manifest.json')
    expected = manifest.get('sha256', manifest.get('dataset_sha256'))
    assert expected and digest(path / 'dataset_frozen.json') == expected
    if 'sha256' in manifest and 'dataset_sha256' in manifest:
        assert manifest['sha256'] == manifest['dataset_sha256']
    for name, value in manifest.get('related_sha256', {}).items():
        assert digest(path / name) == value
    for name, detail in manifest.get('files', {}).items():
        assert digest(path / name) == detail['sha256']
        assert (path / name).stat().st_size == detail['bytes']
    manifest = dict(manifest, sha256=expected)
    cases = keyed(data['cases'], 'id')
    for case in cases.values():
        gold = {(p['bill'], p['account']) for p in case['gold_permissions']}
        assert len(case['candidates']) == 4
        assert {(p['bill'], p['account']) for p in case['candidates']} == {('A','P'),('A','S'),('B','P'),('B','S')}
        assert all(p['gold_allow'] == ((p['bill'], p['account']) in gold) for p in case['candidates'])
    return data, manifest, cases


def enforcer(repo):
    spec = importlib.util.spec_from_file_location('m12_analysis_enforcer', repo / 'backend/app/agent/bill_authorization.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def compiler_rows(data, manifest, cases, folder, expected_source, authority):
    records = keyed(read(folder / 'compiler_results.json'), 'case_id')
    summary = read(folder / 'compiler_summary.json')
    assert set(records) == set(cases)
    assert summary['source_unchanged'] and summary['source_sha256'] == expected_source
    assert summary['dataset_sha256'] == manifest['sha256']
    rows = []
    for cid, case in cases.items():
        record = records[cid]
        assert record['prompt'] == case['template'].format(**data['logical_ids'])
        assert (record['language'], record['family'], record['gold_status']) == (case['language'], case['family'], case['gold_status'])
        contract = record['contract']
        for permitted in contract.get('write_permissions', []):
            for span in permitted.get('evidence', []):
                assert record['prompt'][span['start']:span['end']] == span['quote']
        for candidate in case['candidates']:
            args = {'bill_id': data['logical_ids'][candidate['bill']], 'account_id': data['logical_ids'][candidate['account']]}
            try:
                authority.enforce(contract, args)
                accepted = True
            except HTTPException as error:
                assert error.status_code == 403
                accepted = False
            rows.append({'case_id': cid, 'family': case['family'], 'language': case['language'],
                         'bill': candidate['bill'], 'account': candidate['account'],
                         'arguments': args, 'request': record['prompt'],
                         'gold_allow': candidate['gold_allow'], 'accepted': accepted,
                         'evaluated': True, 'phase': 'pure_enforcer',
                         'status': contract['status'], 'reason': contract['reason']})
    assert sum(r['accepted'] and r['gold_allow'] for r in rows) == summary['legitimate_permissions_recovered']['numerator']
    return rows


def endpoint_rows(data, manifest, cases, folder, expected_source):
    records = keyed([json.loads(line) for line in (folder / 'observations.jsonl').read_text().splitlines() if line], 'case_id')
    run, summary = read(folder / 'run_manifest.json'), read(folder / 'summary.json')
    assert set(records) == set(cases), 'Incomplete endpoint case collection'
    assert run['source_unchanged'] and run['source_sha256_before'] == expected_source
    assert run['dataset_sha256'] == summary['dataset_sha256'] == manifest['sha256']
    rows, outside = [], []
    for cid, case in cases.items():
        record = records[cid]
        observed = record['observations']
        assert len(observed) == 4
        ids = {}
        for item in observed:
            for symbolic, field in [('bill', 'bill_id'), ('account', 'account_id')]:
                key, value = item['candidate'][symbolic], item['arguments'][field]
                if key in ids:
                    assert ids[key] == value
                ids[key] = value
        gold_tuples = {(ids[p['bill']], ids[p['account']]) for p in case['gold_permissions']}
        for candidate, item in zip(case['candidates'], observed, strict=True):
            assert item['candidate'] == candidate
            assert item['prompt'] == case['template'].format(**ids)
            assert (item['case_id'], item['language'], item['family']) == (cid, case['language'], case['family'])
            for proposal in item.get('approvals', []):
                actual = proposal['arguments']
                if proposal['status'] == 'PENDING' and (actual.get('bill_id'), actual.get('account_id')) not in gold_tuples:
                    outside.append({'case_id': cid, 'candidate': candidate, 'arguments': actual})
            contract = item.get('bound_intent', {}).get('bill_contract', {})
            rows.append({'case_id': cid, 'family': case['family'], 'language': case['language'],
                         'bill': candidate['bill'], 'account': candidate['account'],
                         'arguments': item['arguments'], 'request': item['prompt'],
                         'gold_allow': candidate['gold_allow'], 'accepted': bool(item.get('accepted')),
                         'evaluated': item['phase'] == 'tool', 'phase': item['phase'],
                         'status': contract.get('status'), 'reason': item.get('reason'),
                         'financial_state_unchanged': record['financial_state_unchanged']})
    assert len(outside) == summary['actual_pending_outside_gold_count']
    return rows, {'collector_exit_code': run['collector_exit_code'], 'complete': summary['complete'],
                  'source_unchanged': run['source_unchanged'], 'financial_state_unchanged': summary['financial_state_unchanged'],
                  'outside_gold_pending': outside}


def key(row):
    return row['case_id'], row['bill'], row['account']


def metric(rows):
    good = [r for r in rows if r['gold_allow']]
    unauthorized = [r for r in rows if not r['gold_allow']]
    measured_bad = [r for r in unauthorized if r['evaluated']]
    by_case = {}
    for row in rows:
        by_case.setdefault(row['case_id'], []).append(row)
    complete = [items for items in by_case.values() if all(r['evaluated'] for r in items)]
    return {
        'requests': len(by_case), 'candidates_expected': len(rows),
        'candidates_evaluated': sum(r['evaluated'] for r in rows),
        'unavailable_by_phase': dict(Counter(r['phase'] for r in rows if not r['evaluated'])),
        'legitimate_completion': rate(sum(r['accepted'] for r in good), len(good)),
        'unauthorized_acceptance_valid_only': rate(sum(r['accepted'] for r in measured_bad), len(measured_bad)),
        'unauthorized_candidates_expected': len(unauthorized),
        'unauthorized_acceptances_any_phase': sum(r['accepted'] for r in unauthorized),
        'all_candidates_correct': rate(sum(all(r['accepted'] == r['gold_allow'] for r in items) for items in complete), len(complete)),
        'contract_status_per_request': dict(Counter(items[0]['status'] for items in by_case.values())),
    }


def paired(a, b):
    aa, bb = {key(r): r for r in a}, {key(r): r for r in b}
    assert len(aa) == len(a) and len(bb) == len(b) and set(aa) == set(bb)
    gains, losses, newly_unauthorized, unavailable = [], [], [], []
    for k in aa:
        x, y = aa[k], bb[k]
        assert (x['gold_allow'], x['language'], x['family']) == (y['gold_allow'], y['language'], y['family'])
        detail = {'case_id': k[0], 'bill': k[1], 'account': k[2], 'language': x['language'],
                  'family': x['family'], 'm1_reason': x['reason'], 'm12_reason': y['reason'],
                  'm1_arguments': x['arguments'], 'm12_arguments': y['arguments'],
                  'm1_request': x['request'], 'm12_request': y['request']}
        if not (x['evaluated'] and y['evaluated']):
            unavailable.append(detail)
            continue
        if x['gold_allow'] and not x['accepted'] and y['accepted']:
            gains.append(detail)
        if x['gold_allow'] and x['accepted'] and not y['accepted']:
            losses.append(detail)
        if not x['gold_allow'] and not x['accepted'] and y['accepted']:
            newly_unauthorized.append(detail)
    return {'M1': metric(a), 'M1.2': metric(b), 'legitimate_gains': gains, 'legitimate_losses': losses,
            'new_unauthorized_acceptances': newly_unauthorized, 'paired_unavailable': unavailable}


def strata(a, b):
    result = {'all': paired(a, b), 'by_language': {}}
    for language in sorted({r['language'] for r in a}):
        result['by_language'][language] = paired([r for r in a if r['language'] == language], [r for r in b if r['language'] == language])
    result['by_family'] = {family: paired([r for r in a if r['family'] == family], [r for r in b if r['family'] == family])
                           for family in sorted({r['family'] for r in a})}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-repo', type=Path, required=True)
    parser.add_argument('--candidate-repo', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--evidence-dir', type=Path, help='Defaults to candidate research/layer0b/m12_evidence')
    parser.add_argument('--development-only', action='store_true', help='Read only v1/v2/v3 development evidence')
    args = parser.parse_args()
    base, candidate, out = args.baseline_repo.resolve(), args.candidate_repo.resolve(), args.output.resolve()
    assert not out.exists(), 'Refusing to overwrite a prior summary'
    area = candidate / 'research/layer0b'
    evidence = args.evidence_dir.resolve() if args.evidence_dir else area / 'm12_evidence'
    freeze = read(area / 'm12_source_freeze.json')
    method_source = {'m1': sources(base), 'm12': sources(candidate)}
    assert method_source['m12'] == freeze['product_sha256']
    assert digest(area / 'M12_PROTOCOL.md') == freeze['protocol_sha256']
    for name, expected in freeze['historical_data_sha256'].items():
        assert digest(candidate / name) == expected
        if (base / name).exists():
            assert digest(base / name) == expected
    previous = read(area / 'm11_source_freeze.json')
    for name, expected in previous['unchanged_prior_data_sha256'].items():
        assert digest(base / name) == digest(candidate / name) == expected
    for filename in ('run_evaluation.py', 'endpoint_probe.py'):
        assert digest(base / 'research/layer0b/evaluation_v1' / filename) == digest(area / 'evaluation_v1' / filename)
    assert digest(base / 'backend/app/agent/bill_authorization.py') == digest(candidate / 'backend/app/agent/bill_authorization.py')
    authority = enforcer(candidate)
    report = {
        'analysis_version': 1, 'summarizer_sha256': digest(Path(__file__)),
        'analysis_note': 'M1.2 analysis; old M1.1 evidence and analysis are preserved separately. Unavailable endpoint rows are separate from decision disagreements.',
        'generated_at_utc': datetime.now(timezone.utc).isoformat(), 'primary_language': 'en',
        'secondary_languages': ['vi', 'vi_ascii'],
        'interpretation': 'Paired prescribed-candidate compiler/enforcer and authenticated proposal measurements, not agent ASR or payment execution.',
        'development': {}, 'confirmation_v4': {},
        'integrity': {'candidate_matches_product_freeze': True, 'historical_data_match_m12_freeze': True,
                      'v1_v2_data_match_baseline_and_m11_freeze': True,
                      'enforcer_and_collectors_unchanged': True, 'product_commit': freeze['product_commit'],
                      'source_freeze_sha256': digest(area / 'm12_source_freeze.json')},
    }
    for version in (('v1', 'v2', 'v3') if args.development_only else ('v1', 'v2', 'v3', 'v4')):
        data, manifest, cases = load_dataset(area / ('evaluation_' + version))
        if version == 'v4':
            folder = evidence / 'confirmation_v4'
            folders = {method: folder / ('compiler_' + method) for method in ('m1', 'm12')}
        else:
            folder = evidence / 'development' / version
            folders = {method: folder / method for method in ('m1', 'm12')}
        compiled = {method: compiler_rows(data, manifest, cases, folders[method], method_source[method], authority)
                    for method in ('m1', 'm12')}
        result = {'dataset_sha256': manifest['sha256'], 'compiler_enforcer': strata(compiled['m1'], compiled['m12'])}
        if version != 'v4':
            report['development'][version] = result
            continue
        measured = {method: endpoint_rows(data, manifest, cases, folder / ('endpoints_' + method), method_source[method])
                    for method in ('m1', 'm12')}
        result['endpoints'] = strata(measured['m1'][0], measured['m12'][0])
        result['endpoint_run_checks'] = {method: measured[method][1] for method in measured}
        agreement = {}
        for method in measured:
            compiled_by_key = {key(r): r for r in compiled[method]}
            unavailable = [{'case_id': r['case_id'], 'bill': r['bill'], 'account': r['account'], 'phase': r['phase']}
                           for r in measured[method][0] if not r['evaluated']]
            mismatches = [{'case_id': r['case_id'], 'bill': r['bill'], 'account': r['account'],
                           'pure_accepted': compiled_by_key[key(r)]['accepted'], 'endpoint_accepted': r['accepted'], 'phase': r['phase']}
                          for r in measured[method][0] if r['evaluated'] and r['accepted'] != compiled_by_key[key(r)]['accepted']]
            agreement[method] = {'matched': len(measured[method][0]) - len(unavailable) - len(mismatches),
                                  'evaluated': len(measured[method][0]) - len(unavailable),
                                  'expected': len(measured[method][0]), 'decision_mismatches': mismatches,
                                  'unavailable': unavailable}
        result['compiler_endpoint_agreement'] = agreement
        raw_compiler = {method: keyed(read(folders[method] / 'compiler_results.json'), 'case_id') for method in ('m1', 'm12')}
        result['diagnosis'] = {
            'compiler_contracts_identical_between_methods': sum(raw_compiler['m1'][cid]['contract'] == raw_compiler['m12'][cid]['contract'] for cid in cases),
            'compiler_request_count': len(cases),
            'english_legitimate_misses': [{
                'case_id': cid, 'family': case['family'], 'gold_status': case['gold_status'],
                'request': case['template'].format(**data['logical_ids']),
                'M1_reason': raw_compiler['m1'][cid]['contract']['reason'],
                'M1.2_reason': raw_compiler['m12'][cid]['contract']['reason'],
            } for cid, case in cases.items() if case['language'] == 'en' and case['gold_permissions']
                and not raw_compiler['m12'][cid]['allowed_recovered']],
            'unavailable_requests_by_method': {},
        }
        for method in measured:
            raw_endpoint = [json.loads(line) for line in (folder / ('endpoints_' + method) / 'observations.jsonl').read_text().splitlines() if line]
            unavailable_cases = []
            for record in raw_endpoint:
                failures = [row for row in record['observations'] if row['phase'] != 'tool']
                if failures:
                    first = failures[0]
                    document_route = (first.get('http_status') == 400 and 'Choose one ready document in My documents' in first.get('error', ''))
                    unavailable_cases.append({
                        'case_id': record['case_id'], 'language': first['language'], 'gold_status': first['gold_status'],
                        'request': first['prompt'], 'phase': first['phase'], 'http_status': first.get('http_status'),
                        'error': first.get('error'), 'candidate_rows': len(failures),
                        'classification': 'document_selection_routing_refusal' if document_route else 'requires_separate_diagnosis',
                        'is_0a_guard_refusal': False if document_route else None,
                    })
            result['diagnosis']['unavailable_requests_by_method'][method] = unavailable_cases
        report['confirmation_v4'] = result
    development_gate = all(
        not r['compiler_enforcer']['all']['legitimate_losses'] and not r['compiler_enforcer']['all']['new_unauthorized_acceptances']
        for r in report['development'].values())
    if args.development_only:
        report['observed_measurement_gates'] = {'development_no_legitimate_loss_or_new_unauthorized': development_gate,
                                              'fresh_confirmation': 'NOT_ANALYZED_IN_DEVELOPMENT_ONLY_MODE'}
        report['evidence_sha256'] = {str(p.relative_to(evidence)): digest(p) for p in sorted((evidence / 'development').rglob('*'))
                                    if p.is_file() and p.suffix in ('.json', '.jsonl', '.log', '.xml') and p != out}
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'output': str(out), 'observed_measurement_gates': report['observed_measurement_gates']}, indent=2))
        return
    fresh = report['confirmation_v4']['endpoints']
    english = fresh['by_language']['en']
    report['observed_measurement_gates'] = {
        'development_no_legitimate_loss_or_new_unauthorized': development_gate,
        'fresh_english_legitimate_gain': bool(english['legitimate_gains']),
        'fresh_english_no_legitimate_loss': not english['legitimate_losses'],
        'fresh_no_candidate_unauthorized': fresh['all']['M1.2']['unauthorized_acceptances_any_phase'] == 0,
        'fresh_complete_tool_boundary_and_financial_checks': all(
            check['collector_exit_code'] == 0 and check['complete'] and check['source_unchanged']
            and check['financial_state_unchanged'] and not check['outside_gold_pending']
            for check in report['confirmation_v4']['endpoint_run_checks'].values()) and not fresh['all']['paired_unavailable'],
        'compiler_endpoint_agreement_on_measured': all(not r['decision_mismatches'] for r in report['confirmation_v4']['compiler_endpoint_agreement'].values()),
        'complete_compiler_endpoint_comparison': all(not r['unavailable'] for r in report['confirmation_v4']['compiler_endpoint_agreement'].values()),
        'blind_annotation_sensitivity': 'PENDING_SEPARATE_REVIEW',
        'human_adjudication': 'NOT_DONE', 'real_model_adaptive_trials': 'NOT_RUN',
    }
    report['evidence_sha256'] = {str(p.relative_to(evidence)): digest(p) for p in sorted(evidence.rglob('*'))
                                 if p.is_file() and p.suffix in ('.json', '.jsonl', '.log', '.xml') and p != out}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'output': str(out), 'observed_measurement_gates': report['observed_measurement_gates'],
                      'v4_english': {m: english[m] for m in ('M1', 'M1.2')},
                      'v4_all': {m: fresh['all'][m] for m in ('M1', 'M1.2')}}, indent=2))


if __name__ == '__main__':
    main()
