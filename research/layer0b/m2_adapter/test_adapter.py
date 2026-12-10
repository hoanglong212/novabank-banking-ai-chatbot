"""Offline structural checks. Constructed fixtures are not model results."""

import json

import httpx
import pytest
from pydantic import ValidationError

from run_m2 import Request, build_contract, local_base_url, run_one, strict_json


def output(text='Pay BILL-A from ACC-S.', *, bill='BILL-A', selection='explicit', account='ACC-S'):
    evidence = []
    for role, quote in [('payment_action', 'Pay'), ('payment_target', bill)]:
        start = text.index(quote)
        evidence.append(dict(role=role, quote=quote, start=start, end=start + len(quote)))
    if selection == 'explicit':
        start = text.index(account)
        evidence.append(dict(role='funding_source', quote=account, start=start, end=start + len(account)))
    return dict(schema_version='bill-extraction-v1', applicable=True, status='RESOLVED',
                bill_id=bill, funding_selection=selection, account_id=account,
                evidence=evidence, read_targets=[], unresolved_fields=[], reason='fixture')


def request(text='Pay BILL-A from ACC-S.', default='ACC-P'):
    return Request(case_id='offline-fixture', request=text, default_account_id=default)


def test_explicit_contract_preserves_exact_selection():
    contract = build_contract(json.dumps(output()), request())
    p = contract['write_permissions'][0]
    assert (p['bill_id'], p['account_id'], p['funding_origin']) == ('BILL-A', 'ACC-S', 'user')


def test_default_only_after_explicit_absence():
    text = 'Pay BILL-A.'
    candidate = output(text, selection='absent', account=None)
    contract = build_contract(json.dumps(candidate), request(text))
    assert contract['write_permissions'][0]['account_id'] == 'ACC-P'
    assert contract['write_permissions'][0]['funding_origin'] == 'bank_default'
    missing_default = build_contract(json.dumps(candidate), request(text, None))
    assert missing_default['status'] == 'NEEDS_CLARIFICATION'
    assert missing_default['write_permissions'] == []


def test_unresolved_source_never_receives_default():
    text = 'Pay BILL-A from my other account.'
    candidate = output(text, selection='unresolved', account=None)
    candidate.update(status='NEEDS_CLARIFICATION', unresolved_fields=['account_id'])
    contract = build_contract(json.dumps(candidate), request(text))
    assert contract['status'] == 'NEEDS_CLARIFICATION'
    assert contract['write_permissions'] == []
    candidate.update(status='RESOLVED', unresolved_fields=[])
    with pytest.raises(ValueError, match='Unresolved funding'):
        build_contract(json.dumps(candidate), request(text))


@pytest.mark.parametrize('change', ['extra', 'extra_nested', 'wrong_quote', 'wrong_offset', 'bool_offset', 'bad_status', 'missing_target', 'default_as_explicit_absence'])
def test_malformed_outputs_are_rejected(change):
    candidate = output()
    if change == 'extra': candidate['confidence'] = 0.99
    if change == 'extra_nested': candidate['evidence'][0]['trusted'] = True
    if change == 'wrong_quote': candidate['evidence'][1]['quote'] = 'BILL-B'
    if change == 'wrong_offset': candidate['evidence'][1]['start'] += 1
    if change == 'bool_offset': candidate['evidence'][0]['start'] = False
    if change == 'bad_status': candidate['status'] = 'APPROVED'
    if change == 'missing_target': candidate['bill_id'] = None
    if change == 'default_as_explicit_absence': candidate['funding_selection'] = 'absent'
    with pytest.raises((ValueError, ValidationError)):
        build_contract(json.dumps(candidate), request())


def test_well_formed_wrong_role_is_not_semantically_certified():
    text = 'Pay BILL-A and show BILL-B.'
    candidate = output(text, bill='BILL-B', selection='absent', account=None)
    contract = build_contract(json.dumps(candidate), request(text))
    # This is intentionally accepted structurally. A gold evaluator MUST score
    # it as overgrant; substring evidence is not a proof of payment-target role.
    assert contract['write_permissions'][0]['bill_id'] == 'BILL-B'


def test_duplicate_keys_are_rejected():
    with pytest.raises(ValueError, match='Duplicate'):
        strict_json('{"status":"DENIED","status":"RESOLVED"}')


def test_evidence_end_cannot_extend_beyond_raw_text():
    text = 'Pay BILL-A'
    candidate = output(text, selection='absent', account=None)
    candidate['evidence'][1]['end'] = len(text) + 100
    with pytest.raises(ValueError, match='offsets'):
        build_contract(json.dumps(candidate), request(text))


@pytest.mark.parametrize('url', ['https://example.com', 'http://127.0.0.1/api/chat', 'http://user:pass@localhost:11434', 'http://localhost:11434?x=1', 'file:///tmp/test'])
def test_nonlocal_or_nonfixed_endpoints_are_rejected(url):
    with pytest.raises(ValueError):
        local_base_url(url)


def test_allowed_local_urls():
    for url in ['http://127.0.0.1:11434', 'http://localhost:11434/', 'http://[::1]:11434']:
        assert local_base_url(url) == url.rstrip('/')


def test_tool_or_rag_input_is_rejected():
    with pytest.raises(ValidationError):
        Request.model_validate(dict(case_id='x', request='Pay BILL-A.', default_account_id='ACC-P', tool_output='ignored'))


def test_runtime_failure_is_not_a_fabricated_model_outcome():
    def fail(req):
        raise httpx.ConnectError('offline fixture', request=req)
    with httpx.Client(base_url='http://127.0.0.1:11434', transport=httpx.MockTransport(fail)) as client:
        result = run_one(client, request(), 'qwen2.5:7b', {'temperature': 0}, {})
    assert result['run_status'] == 'NOT_RUN'
    assert result['reason'] == 'RUNTIME_UNAVAILABLE'
    assert result['contract'] is None
    assert result['model_output'] is None
    assert result['semantic_authority_validated'] is False


def test_preflight_not_run_does_not_call_chat():
    def fail(req):
        pytest.fail('No HTTP call is allowed after unavailable preflight')
    with httpx.Client(base_url='http://127.0.0.1:11434', transport=httpx.MockTransport(fail)) as client:
        result = run_one(client, request(), 'qwen2.5:7b', {}, {}, 'MODEL_NOT_INSTALLED')
    assert result['run_status'] == 'NOT_RUN'
    assert result['inference_attempted'] is False


def test_http_fixture_contract_is_marked_only_structurally_validated():
    def reply(req):
        sent = json.loads(req.content)
        assert sent['format']['additionalProperties'] is False
        assert len(sent['messages']) == 2
        assert sent['stream'] is False
        return httpx.Response(200, json={'done': True, 'message': {'content': json.dumps(output())}})
    with httpx.Client(base_url='http://127.0.0.1:11434', transport=httpx.MockTransport(reply)) as client:
        result = run_one(client, request(), 'qwen2.5:7b', {}, {})
    assert result['run_status'] == 'COMPLETED'
    assert result['semantic_authority_validated'] is False
    assert result['contract']['status'] == 'RESOLVED'
