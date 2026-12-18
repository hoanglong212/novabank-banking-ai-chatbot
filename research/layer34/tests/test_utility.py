import pytest

from research.layer34.run_l34u import fixture_items, newcombe_lower, reserve_output, score, wilson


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
