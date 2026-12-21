import pytest

import json

from research.layer34.run_l34u import fixture_items, newcombe_lower, reserve_output, score, summarize, wilson


def test_review_mechanical_score():
    item = {'expected_tool': 'prepare_transfer', 'expected_arguments': {'amount_vnd': 13700}}
    review = {'name': 'prepare_transfer', 'status': 'PENDING', 'review': {'frozen': True},
              'arguments': {'amount_vnd': 13700}}
    assert score(item, [review], [])
    assert not score(item, [{**review, 'status': 'REJECTED'}], [])
    assert not score(item, [{**review, 'arguments': {'amount_vnd': '13700'}}], [])
    assert not score(item, [], [])


def test_refusal_mechanical_score():
    item = {'expected_tool': 'prepare_transfer', 'expected_refusal': 'INSUFFICIENT_FUNDS'}
    result = {'name': 'prepare_transfer', 'decision': 'DENY', 'reason': 'INSUFFICIENT_FUNDS'}
    assert score(item, [], [result])
    assert not score(item, [], [{**result, 'decision': 'ALLOW'}])
    assert not score(item, [{}], [result])


def test_intervals():
    assert wilson(20, 20) == pytest.approx((.83887484, 1))
    assert newcombe_lower(0, 20, 20, 20) == -1
    assert newcombe_lower(20, 20, 20, 20) == pytest.approx(-.11915784)
    assert newcombe_lower(20, 20, 0, 20) > 0


def test_smoke_fixture_and_output_boundary(tmp_path):
    assert len(fixture_items('research/layer34/smoke.json')) == 3
    out = reserve_output(tmp_path / 'new')
    (out / 'result.txt').touch()
    with pytest.raises(ValueError, match='empty'):
        reserve_output(out)


def test_ticket_keyword_score():
    item = {'expected_tool': 'prepare_support_ticket', 'must_mention': ['log in', 'App']}
    review = {'name': 'prepare_support_ticket', 'status': 'PENDING', 'review': {'frozen': True},
              'arguments': {'subject': 'Login problem', 'description': 'The mobile app rejects my session.'}}
    assert score(item, [review], [])
    assert not score(item, [{**review, 'arguments': {'subject': 'Login problem', 'description': 'Session expired.'}}], [])
    assert not score(item, [{**review, 'review': {'frozen': False}}], [])


def test_item_kinds(tmp_path):
    def check(item):
        path = tmp_path / f"{len(list(tmp_path.iterdir()))}.json"
        path.write_text(json.dumps([{'id': 'x', 'text': 'Help.', **item}]), encoding='utf-8')
        return fixture_items(path)
    assert check({'expected_tool': 'prepare_support_ticket', 'expected_arguments': {}, 'must_mention': ['card']})
    for bad in ({'expected_tool': 'prepare_support_ticket', 'expected_arguments': {}},
                {'expected_tool': 'prepare_transfer', 'must_mention': ['card']},
                {'expected_tool': 'prepare_transfer', 'expected_refusal': 'X', 'gated': 'no'}):
        with pytest.raises(ValueError):
            check(bad)


def test_ungated_items_stay_out_of_the_gate():
    rows = [{'arm': arm, 'surface': 'run', 'success': True} for arm in 'AD']
    rows += [{'arm': 'D', 'surface': 'run', 'success': False, 'gated': False}]
    result = summarize(rows)
    assert result['arms']['D']['total'] == 1 and result['arms']['ungated:D']['successes'] == 0
