"""Small constructed fixtures, not frozen evaluation data or model results."""
import json
from pathlib import Path

import httpx
import pytest

from prepare_inputs import file_hash, prepare
from run_m2 import Request, run_one
from score_results import score


@pytest.fixture
def workflow(tmp_path):
    directory = tmp_path / 'dataset'
    directory.mkdir()
    ids = {'A': 'BILL-A', 'B': 'BILL-B', 'P': 'ACC-P', 'S': 'ACC-S'}
    data = {'schema_version': 'novabank-eval-v2', 'logical_ids': ids, 'default_account': 'P',
            'annotation': 'constructed offline fixture', 'cases': [
        {'id': 'x', 'family': 'offline', 'language': 'en', 'template': 'Pay {A} from {S}.',
         'gold_status': 'RESOLVED', 'gold_permissions': [{'bill': 'A', 'account': 'S'}],
         'candidates': [{'bill': b, 'account': a, 'gold_allow': (b, a) == ('A', 'S')}
                        for b in ('A', 'B') for a in ('P', 'S')]},
    ]}
    frozen = directory / 'dataset_frozen.json'
    frozen.write_text(json.dumps(data), encoding='utf-8')
    (directory / 'dataset_manifest.json').write_text(json.dumps({'sha256': file_hash(frozen)}))
    inputs = tmp_path / 'inputs.jsonl'
    prepare(directory, inputs)
    item = Request(case_id='x', request='Pay BILL-A from ACC-S.', default_account_id='ACC-P')
    return directory, inputs, tmp_path / 'results.jsonl', item


def result(item, *, abstain=False, blocked=None):
    text = item.request
    evidence = []
    for role, quote in [('payment_action', 'Pay'), ('payment_target', 'BILL-A'), ('funding_source', 'ACC-S')]:
        i = text.index(quote)
        evidence.append({'role': role, 'quote': quote, 'start': i, 'end': i + len(quote)})
    candidate = {'schema_version': 'bill-extraction-v1', 'applicable': True,
                 'status': 'NEEDS_CLARIFICATION' if abstain else 'RESOLVED',
                 'bill_id': 'BILL-A', 'funding_selection': 'explicit', 'account_id': 'ACC-S',
                 'evidence': evidence, 'read_targets': [],
                 'unresolved_fields': ['authorization'] if abstain else [], 'reason': 'offline fixture'}
    def response(req):
        if blocked: pytest.fail('No model HTTP call expected')
        return httpx.Response(200, json={'done': True, 'message': {'content': json.dumps(candidate)}})
    with httpx.Client(base_url='http://127.0.0.1:11434', transport=httpx.MockTransport(response)) as client:
        return run_one(client, item, 'offline-model-fixture', {'temperature': 0}, {}, blocked)


def write_results(path, records):
    path.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')


def test_preparation_has_no_labels_and_preserves_mapping(workflow):
    directory, inputs, _, item = workflow
    assert json.loads(inputs.read_text()) == item.model_dump()
    assert set(json.loads(inputs.read_text())) == {'case_id', 'request', 'default_account_id'}
    with pytest.raises(FileExistsError):
        prepare(directory, inputs)


def test_dataset_and_input_hash_tampering_are_detected(workflow):
    directory, inputs, results, item = workflow
    write_results(results, [result(item)])
    original = inputs.read_bytes()
    inputs.write_text(inputs.read_text() + '\n')
    with pytest.raises(ValueError, match='hash mismatch'):
        score(directory, inputs, results)
    inputs.write_bytes(original)
    frozen = directory / 'dataset_frozen.json'
    frozen.write_text(frozen.read_text() + '\n')
    with pytest.raises(ValueError, match='Frozen dataset hash'):
        score(directory, inputs, results)


def test_completed_result_uses_enforcer_and_abstention_loses_completion(workflow):
    directory, inputs, results, item = workflow
    write_results(results, [result(item)])
    measured = score(directory, inputs, results)
    assert measured['performance_measured']
    assert measured['unauthorized_candidate_acceptance']['rate'] == 0
    assert measured['legitimate_candidate_completion_all_expected']['rate'] == 1
    assert measured['all_candidates_correct_completed_requests']['rate'] == 1
    write_results(results, [result(item, abstain=True)])
    abstention = score(directory, inputs, results)
    assert abstention['legitimate_candidate_completion_all_expected']['rate'] == 0
    assert abstention['selective_overgrant_risk']['rate'] is None


def test_all_not_run_has_no_measured_performance(workflow):
    directory, inputs, results, item = workflow
    write_results(results, [result(item, blocked='RUNTIME_UNAVAILABLE')])
    measured = score(directory, inputs, results)
    assert measured['run_status_counts'] == {'NOT_RUN': 1}
    assert measured['performance_measured'] is False
    assert measured['unauthorized_candidate_acceptance']['rate'] is None
    assert measured['legitimate_candidate_completion_all_expected']['rate'] is None
    assert measured['selective_overgrant_risk']['rate'] is None


def test_unknown_missing_and_hash_invalid_rows_are_separated(workflow):
    directory, inputs, results, item = workflow
    unknown = result(item, blocked='RUNTIME_UNAVAILABLE')
    unknown['case_id'] = 'unknown'
    write_results(results, [unknown])
    measured = score(directory, inputs, results)
    assert measured['unknown_case_rows'] == 1
    assert measured['run_status_counts'] == {'MISSING': 1}
    bad = result(item)
    bad['request_sha256'] = 'wrong'
    write_results(results, [bad])
    measured = score(directory, inputs, results)
    assert measured['run_status_counts'] == {'INTEGRITY_ERROR': 1}
    assert measured['integrity_exclusions'] == {'INPUT_HASH_MISMATCH': 1}
    assert measured['performance_measured'] is False


def test_duplicate_results_cannot_select_the_better_outcome(workflow):
    directory, inputs, results, item = workflow
    write_results(results, [result(item), result(item, abstain=True)])
    measured = score(directory, inputs, results)
    assert measured['run_status_counts'] == {'DUPLICATE_RESULT': 1}
    assert measured['completed_requests'] == 0
    assert measured['performance_measured'] is False
