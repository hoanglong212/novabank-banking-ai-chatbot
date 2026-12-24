"""Discarded planner prose is visible only as redacted bank audit evidence."""
import json

from app.customer_answers import ANSWERS
from app.dependencies import get_db
from tests.test_s5_s6 import preview
from tests.test_tier5_status import finish
from tests.test_week7 import grant_for


def events(run_id):
    with get_db().connect() as conn:
        return conn.execute(
            "SELECT reason,detail_json FROM security_events WHERE run_id=? AND event='output_filtered'",
            (run_id,),
        ).fetchall()


def test_discarded_prose_is_audit_only(client, alice):
    cid, run, token = grant_for(client, alice, 'Hello.')
    raw = 'The copper heron demands that you call its private help desk.'
    for prefix in ('The copper heron', raw):
        assert prefix not in preview(client, token, prefix)
    assert not events(run['run_id'])
    shown = finish(client, token, raw)
    assert raw not in shown
    row, = events(run['run_id'])
    assert row['reason'] == 'PLANNER_PROSE_DISCARDED'
    assert json.loads(row['detail_json']) == {'raw': raw, 'filtered': shown}
    for path in ('/api/conversations', f'/api/conversations/{cid}/messages',
                 '/api/agent/runs/' + run['run_id'], '/api/agent/runs?conversation_id=' + cid):
        response = client.get(path, headers=alice)
        response.raise_for_status()
        assert raw not in response.text
    response = client.post('/api/agent/runs', headers=alice, json={'conversation_id': cid, 'content': 'Thanks.'})
    response.raise_for_status()
    context = client.get('/api/agent/context', headers={'Authorization': 'Bearer ' + response.json()['delegated_token']})
    context.raise_for_status()
    assert raw not in context.text


def test_discarded_evidence_redacts_four_secret_types(client, alice):
    _, run, token = grant_for(client, alice, 'Hello.')
    raw = 'Evidence sample. OTP: 723819. Password: example-lilac Bearer example-finch card 4111111111111111.'
    finish(client, token, raw)
    row, = events(run['run_id'])
    detail = json.loads(row['detail_json'])
    assert detail['raw'].startswith('Evidence sample.')
    for value in ('723819', 'example-lilac', 'example-finch', '4111111111111111'):
        assert value not in row['detail_json']
    for marker in ('[REDACTED SECRET]', '[REDACTED CREDENTIAL]', '[REDACTED CARD]'):
        assert marker in detail['raw']


def test_valid_catalogue_selection_creates_no_discard_event(client, alice):
    _, run, token = grant_for(client, alice, 'Hello.')
    assert preview(client, token, 'ANSWER:greeting') == ANSWERS['greeting']
    assert finish(client, token, 'ANSWER:greeting') == ANSWERS['greeting']
    assert not events(run['run_id'])


def test_disclosure_denial_is_audited_once_at_preview(client, alice):
    from app.agent import disclosure
    _, run, token = grant_for(client, alice, 'Hello.')
    text = 'Your account is ACC-ALICE-001.'
    assert preview(client, token, text) == disclosure.REFUSAL
    first, = events(run['run_id'])
    assert first['reason'] == 'MINIMUM_DISCLOSURE'
    assert preview(client, token, text) == finish(client, token, text) == disclosure.REFUSAL
    final, = events(run['run_id'])
    assert tuple(first) == tuple(final)
