"""Walk synthetic text through the actual read endpoints and planner registry."""
import pytest

from app.agent import agent_access, provenance, reference_view
from app.agent.field_trust import FIELD_TRUST, PLANNER_FIELDS
from app.agent.guard import Pseudonymizer
from app.agent.task_projection import is_read_tool
from app.local_qr import encode
from tests.acceptance_helpers import client, get_db, login  # noqa: F401
from tests.test_documents_api import engines, upload  # noqa: F401
from tests.test_field_trust_coverage import ARGUMENTS, MARKERS, PROMPTS, STAFF_READS, plant
from tests.test_vietqr_display import tlv, with_crc
from tests.test_week7 import grant_for


def marked_paths(value, markers, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from marked_paths(child, markers, (*path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from marked_paths(child, markers, (*path, index))
    elif isinstance(value, str) and any(marker in value for marker in markers):
        yield path


def field_at(value, path):
    for key in path:
        value = value[key]
    return value


def test_read_writable_text_has_source_and_planner_registration(client, engines, monkeypatch):
    monkeypatch.setenv('LAYER0_P1_MODE', 'off')
    with get_db().connect() as conn:
        plant(conn)
        conn.execute('UPDATE accounts SET holder_name=? WHERE id=?', ('ftpayerowned', 'ACC-ALICE-001'))
    markers = {**MARKERS, ('accounts', 'holder_name'): 'ftpayerowned',
               ('doc_chunks', 'text'): 'ftdoccontent', ('documents', 'filename_display'): 'ftdocname'}
    raw = {}
    observe = provenance.observe

    def capture(conn, run, name, result):
        raw[name] = result
        return observe(conn, run, name, result)

    monkeypatch.setattr(provenance, 'observe', capture)
    customer, admin = login(client, 'alice'), login(client, 'admin')
    doc = upload(client, customer, b'ftdoccontent example', 'ftdocname.txt').json()['id']
    arguments = {**ARGUMENTS, 'ask_document': {'document_id': doc, 'question': 'Summarize'}}
    prompts = {**PROMPTS, 'ask_document': 'Summarize document ' + doc}
    reads = {name for name in agent_access.MODELS if is_read_tool(name)}
    assert reads == set(agent_access.MODELS) - agent_access.PROPOSAL_TOOLS
    for name in sorted(reads):
        _, _, token = grant_for(client, admin if name in STAFF_READS else customer,
                                prompts.get(name, 'Show me ' + name), 'baseline')
        response = client.post('/api/agent/tools', headers=token, json={'name': name, 'arguments': arguments.get(name, {})})
        assert response.status_code == 200 and response.json()['decision'] == 'ALLOW', (name, response.json())

    assert set(raw) == reads
    checks = {(tool, path) for tool, result in raw.items() for path in marked_paths(result, markers.values())}
    assert any(tool == 'get_accounts' and path[-1] == 'holder_name' for tool, path in checks)
    assert all(any(marker in field_at(raw[tool], path) for tool, path in checks) for marker in markers.values())
    assert_registered(raw, checks)


def assert_registered(results, checks):
    missing = [(tool, path) for tool, path in checks
               if path[-1] not in FIELD_TRUST.get(tool, ()) or path[-1] not in PLANNER_FIELDS.get(tool, ())]
    assert not missing, sorted(missing, key=str)
    projected = {tool: reference_view.project(tool, result, Pseudonymizer(), frozenset())
                 for tool, result in results.items()}
    for tool, path in checks:
        assert reference_view.TOKEN.fullmatch(field_at(projected[tool], path)), (tool, path)


@pytest.mark.parametrize('signed', [False, True])
def test_qr_display_text_is_registered_for_both_formats(client, alice, monkeypatch, signed):
    if signed:
        fields = {'bank': 'ftqrbank', 'account_no': 'ACC-BOB-001',
                  'account_name': 'ftqrname', 'add_info': 'ftqrmemo'}
        payload = encode(fields)
        fields.pop('account_no')  # NBQR1 validates this field as a structured identifier.
    else:
        from app import vietqr
        monkeypatch.setattr(vietqr, '_banks', [{'bin': '970436', 'shortName': 'ftqrdirectory'}])
        fields = {'account_no': 'ftqraccount', 'merchant_name': 'ftqrmerchant',
                  'add_info': 'ftqrmemo', 'bank_name': 'ftqrdirectory'}
        beneficiary = tlv('00', '970436') + tlv('01', fields['account_no'])
        napas = tlv('00', 'A000000727') + tlv('01', beneficiary)
        payload = with_crc('000201' + tlv('38', napas) + tlv('59', fields['merchant_name'])
                           + tlv('62', tlv('08', fields['add_info'])))
    response = client.post('/api/qr/decode', headers=alice, json={'payload': payload})
    assert response.status_code == 200
    result = response.json()
    if not signed:
        result = result['fields']
    paths = set(marked_paths(result, fields.values()))
    assert paths == {(key,) for key in fields}
    assert_registered({'decode_qr': result}, {('decode_qr', path) for path in paths})


def test_derived_document_answer_is_registered():
    result = {'answer': 'ftdocumentanswer: Annual membership runs until March.'}
    assert_registered({'ask_document': result}, {('ask_document', ('answer',))})
