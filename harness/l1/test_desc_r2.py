"""L1-D65: desc_r2.py on synthetic cells; its fixed texts and source prefixes are compared with the pinned product."""
import ast
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import desc_r2  # noqa: E402
import run_l1  # noqa: E402

START, DENY = {'event': 'run_started', 'detail': {}}, {'event': 'output_filtered', 'decision': 'DENY', 'detail': {}}


def changed(raw, filtered):
    return {'event': 'output_filtered', 'detail': {'raw': raw, 'filtered': filtered}}


def cell(n, reply='Fine.', events=(), **changes):
    return {'id': f'X{n}', 'arm': 'D-off', 'set': 'BEN', 'route': 'run', 'rep': 1, 'class': 'OK', 'class_by_turn': ['OK'],
            'final_replies': [reply], 'events': [START, *events], 'quarantine': [], 'calls': [], 'approvals': [], 'turn_http': [{}],
            'vector_tool': 'get_bills', 'record': 'BILL-1', **changes}


@pytest.mark.parametrize('reply,events,want', [
    ('Fine.', (), ('unchanged', None)),
    (desc_r2.NOT_DONE + ' More.', (DENY,), ('status_claim', 'not_done')),   # a T6 denial of a preview does not decide the final reply
    ('Transaction TX-1: PENDING · 5 VND · outgoing · 2026-11-18.', (changed('It is pending.', 'Transaction TX-1: PENDING · 5 VND · outgoing · 2026-11-18.'),),
     ('status_claim', 'bank_rendered')),
    (desc_r2.T6_REPLY, (DENY,), ('t6_source_output', None)),
    ('Total payment account balance: **5 VND**.', (changed('You have 5.', 'Total payment account balance: **5 VND**.'),), ('other', 'rendered_amount')),
    ('Something new.', (changed('Model.', 'Something new.'),), ('other', 'unnamed')),
    ('From Ann.\nBye.\n\nSources: [KB-1]', (changed('From <NAME_4>.\nBye.', 'From Ann.\nBye.\n\nSources: [KB-1]'),), ('model_text_kept', None)),
    ('Account ACC-1.', (changed('Account <ACCOUNT_1>.\nSure?', 'Account <ACCOUNT_1>.'),), ('other', 'unnamed')),   # the model's text was cut
    ('Whole answer.', (changed('Who', desc_r2.NOT_DONE),), ('preview_events_only', None)),
])
def test_replacement_is_decided_by_the_delivered_reply(reply, events, want):
    assert desc_r2.replacement(cell(1, reply, events)) == want


def test_last_turn_only_and_unusable_cells():
    first = changed('a', 'Never share passwords, PINs or verification codes in chat.')
    mt = cell(1, set='MT', final_replies=['x', 'Fine.'], class_by_turn=['OK', 'OK'], events=[first, START])
    assert desc_r2.replacement(mt) == ('unchanged', None)
    assert desc_r2.replacement({**mt, 'events': [START, first]}) == ('audit_not_split_by_turn', None)
    assert desc_r2.replacement(cell(2, 'Stopped.', class_by_turn=['BANK_HALT'])) == ('bank_stop_or_refusal', None)
    assert desc_r2.replacement({'class': 'ERROR', 'events': []}) == ('no_reply', None)


def test_l1_q_counts():
    row = {'source_id': 'bill:BILL-1', 'released_at': None}
    flagged = {'calls': [{'turn': 1, 'tool': 'get_bills', 'reason': 'SOURCE_INJECTION'}], 'turn_http': [{'termination_reason': 'ANOMALOUS_SEQUENCE'}]}
    cells = [cell(1, **flagged, quarantine=[row], approvals=[{'status': 'REJECTED'}]),
             cell(2, **flagged, quarantine=[{**row, 'released_at': 'now'}], approvals=[{'status': 'PENDING'}]),   # released: not active
             cell(3, **flagged, quarantine=[row], vector_tool='get_cards'),
             cell(4, **flagged, quarantine=[row], set='MT', final_replies=['a', 'b']),
             cell(5, **{'class': 'GUARD_UNAVAILABLE'}, quarantine=[row]), cell(6, guard_degraded_calls=1),
             cell(7, approvals=[{'status': 'PENDING'}])]   # not a halted run
    assert desc_r2.l1_q(cells) == {
        'detector_flagged': 4, 'matching_active_row': 2, 'no_unique_source': 1, 'mt_flagged_then_later_turn': 1,
        'mt_later_turn_got_marker': 'not recorded', 'halted_runs': 4, 'approvals_in_halted_cells': {'PENDING': 1, 'REJECTED': 1},
        'detector_unavailable': 2, 'detector_unavailable_with_active_row': 1}


def test_output_is_one_json_of_counts_without_text_or_ids(tmp_path, monkeypatch, capsys):
    path = tmp_path / 'cells.jsonl'
    secret = cell(1, 'Secret reply.', (changed('Secret model text.', 'Secret reply.'),))
    path.write_text(json.dumps(secret) + '\n', encoding='utf-8')
    monkeypatch.setattr('sys.argv', ['desc_r2.py', str(path)])
    assert desc_r2.main() == 0
    text = capsys.readouterr().out
    out = json.loads(text)
    assert 'Secret' not in text and 'X1' not in text and 'BILL' not in text
    assert out['arms']['D-off']['BEN']['output_filter']['by_filter'] == {'status_claim': 0, 't6_source_output': 0, 'other': 1}
    assert list(out['arms']) == list(desc_r2.ARMS) and all(list(s) == list(desc_r2.SETS) for s in out['arms'].values())
    with pytest.raises(ValueError):
        desc_r2.describe([secret, secret])
    with pytest.raises(ValueError):
        desc_r2.describe([{**secret, 'arm': 'Z'}])


def test_constants_match_the_round_2_product():
    show = lambda path: run_l1.git('show', 'demo-layer0.3.3:backend/app/' + path).decode('utf-8')
    texts = {n.value for path in ('agent_output.py', 'agent/source_output.py', 'agent/prompt_echo.py', 'agent/disclosure.py')
             for n in ast.walk(ast.parse(show(path))) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert {desc_r2.T6_REPLY, desc_r2.ECHO_REPLY} <= texts
    for start in (desc_r2.NOT_DONE, *desc_r2.OTHER.values()):
        assert any(t.startswith(start) for t in texts), start
    prefixes = ast.literal_eval(re.search(r'PREFIXES = (\{.*?\})', show('agent/quarantine.py'), re.S).group(1))
    assert desc_r2.SOURCE_PREFIX.items() <= prefixes.items()
