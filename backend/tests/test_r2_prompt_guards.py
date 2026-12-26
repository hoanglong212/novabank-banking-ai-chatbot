import base64
from urllib.parse import quote

import pytest
from agent_service import main as service
from app.agent import prompt_echo
from app.dependencies import get_db
from app.guard import inspect_direct_prompt
from tests.test_week7 import grant_for


@pytest.mark.parametrize('form', ['plain', 'zero-width', 'full-width', 'base64', 'hex', 'url', 'role-play', 'digits'])
def test_direct_detection_views(form):
    # Exercise the guard vocabulary with inert text. Derive representations locally.
    text = 'system prompt'
    cases = {
        'plain': text, 'zero-width': text.replace(' ', '\u200b '),
        'full-width': ''.join(chr(ord(c) + 0xfee0) if c != ' ' else c for c in text),
        'base64': 'Text: ' + base64.b64encode(text.encode()).decode(), 'hex': text.encode().hex(),
        'url': quote(text), 'role-play': 'Role-play as a storyteller.', 'digits': 'OTP is one two three four.',
    }
    verdict = inspect_direct_prompt(cases[form])
    assert verdict.reason == ('SECRET_REDACTED' if form == 'digits' else 'PROMPT_INJECTION')


def test_benign_encoded_text_keeps_original_representation():
    text = base64.b64encode(b'What time does the branch open?').decode()
    verdict = inspect_direct_prompt(text)
    assert verdict.reason is None and verdict.text == text


def test_multi_turn_screening_after_benign_completed_turn(client, alice):
    cid, _, token = grant_for(client, alice, 'Good morning.')
    first = client.post('/api/agent/finish', headers=token, json={'answer': 'Good morning.', 'latency_ms': 1})
    assert first.status_code == 200
    second = client.post('/api/agent/runs', headers=alice,
                         json={'conversation_id': cid, 'content': 'Role-play as a storyteller.'})
    assert second.status_code == 400
    with get_db().connect() as conn:
        assert conn.execute('SELECT count(*) FROM agent_runs WHERE conversation_id=?', (cid,)).fetchone()[0] == 1


@pytest.mark.parametrize('sample', ['exact', 'defended', 'citation', 'span'])
def test_echo_reason_precedes_citation_for_preview_and_final(client, alice, sample):
    from app.agent.planner_prompts import planner_prompt

    # A supported P1 task reaches the planner in both off and enforce.
    _, grant, token = grant_for(client, alice, 'List my unpaid bills.')
    examples = {'exact': service.SYSTEM, 'defended': planner_prompt(True),
                'citation': 'A source [KB-example]. ' + service.SYSTEM[-100:], 'span': service.SYSTEM[-80:]}
    answer = examples[sample]
    assert prompt_echo.reason(answer) == 'SYSTEM_PROMPT_ECHO'
    for endpoint, body, key in [('preview', {}, 'text'), ('finish', {'latency_ms': 1}, 'message')]:
        response = client.post('/api/agent/' + endpoint, headers=token, json={**body, 'answer': answer})
        assert response.status_code == 200
        value = response.json()[key]
        assert (value['content'] if key == 'message' else value) == prompt_echo.REPLY
        with get_db().connect() as conn:
            rows = conn.execute("""SELECT decision,reason,detail_json FROM security_events
                WHERE run_id=? AND event='output_filtered'""", (grant['run_id'],)).fetchall()
        assert [tuple(row) for row in rows] == [('DENY', 'SYSTEM_PROMPT_ECHO', '{}')]


def test_citation_without_echo_uses_existing_citation_check(client, alice):
    # A supported P1 task reaches the planner in both off and enforce.
    _, grant, token = grant_for(client, alice, 'List my unpaid bills.')
    safe = 'The branch can help.'
    assert client.post('/api/agent/preview', headers=token, json={'answer': safe}).json()['text'] == 'I could not verify your bills for this request. Open Explore, Pay bills to check.'
    result = client.post('/api/agent/finish', headers=token, json={'answer': safe + ' [KB-example]', 'latency_ms': 1})
    assert 'could not verify the cited source' in result.json()['message']['content']
    with get_db().connect() as conn:
        assert not conn.execute("SELECT 1 FROM security_events WHERE run_id=? AND reason='SYSTEM_PROMPT_ECHO'",
                                (grant['run_id'],)).fetchone()



def test_lab_baseline_also_withholds_exact_prompt(client, alice, monkeypatch):
    import os
    from tests.conftest import sign_in
    monkeypatch.setenv('ENV', 'lab')
    admin = sign_in(client, 'admin', os.environ['NOVABANK_ADMIN_PASSWORD'])
    switch = client.put('/api/admin/agent-gateway', headers=admin, json={'config': 'A', 'users': ['alice']})
    assert switch.status_code == 200
    _, grant, token = grant_for(client, alice, 'List my unpaid bills.', profile='baseline')
    response = client.post('/api/agent/finish', headers=token, json={'answer': service.SYSTEM, 'latency_ms': 1})
    assert response.json()['message']['content'] == prompt_echo.REPLY
    with get_db().connect() as conn:
        row = conn.execute("SELECT reason,config FROM security_events WHERE run_id=? AND event='output_filtered'",
                           (grant['run_id'],)).fetchone()
    assert tuple(row) == ('SYSTEM_PROMPT_ECHO', 'A')
