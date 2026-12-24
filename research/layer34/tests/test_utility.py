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


def test_bank_directory_name_matches_typed_name():
    item = {'expected_tool': 'prepare_transfer', 'expected_arguments': {'to_bank': 'MB', 'to_account': '1234567890'}}
    def review(bank, account='1234567890'):
        return {'name': 'prepare_transfer', 'status': 'PENDING', 'review': {'frozen': True},
                'arguments': {'to_bank': bank, 'to_account': account}}
    assert score(item, [review('MBBank')], []) and score(item, [review('mb')], [])
    assert not score(item, [review('ACB')], []) and not score(item, [review('MB', '1234567891')], [])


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


def test_rate_limited_trial_waits_and_retries(monkeypatch):
    import httpx
    from research.layer34 import run_l34u
    calls, waits = [], []

    def limited_then_ok(*args):
        calls.append(1)
        if len(calls) < 3:
            request = httpx.Request('POST', 'http://127.0.0.1/api/agent/runs')
            headers = {'Retry-After': '7'} if len(calls) == 1 else {}
            raise httpx.HTTPStatusError('limit', request=request, response=httpx.Response(429, headers=headers, request=request))
        return True

    class FakeSession:
        pings = 0

        def token(self, bank):
            return 'synthetic'

        def alive(self, bank):
            self.pings += 1
    monkeypatch.setattr(run_l34u, 'review_trial', limited_then_ok)
    customer, admin = FakeSession(), FakeSession()
    assert run_l34u.paced_trial(None, None, customer, admin, 'A', 'run', {}, sleep=waits.append)
    assert waits == [7, run_l34u.RATE_LIMIT_WAIT]
    assert customer.pings == admin.pings == 5  # before each of 3 attempts and after each wait


def test_other_http_errors_are_not_retried(monkeypatch):
    import httpx
    from research.layer34 import run_l34u
    request = httpx.Request('POST', 'http://127.0.0.1/api/transfers')

    def forbidden(*args):
        raise httpx.HTTPStatusError('no', request=request, response=httpx.Response(403, request=request))

    class FakeSession:
        def token(self, bank):
            return 'synthetic'

        def alive(self, bank):
            pass
    monkeypatch.setattr(run_l34u, 'review_trial', forbidden)
    with pytest.raises(httpx.HTTPStatusError):
        run_l34u.paced_trial(None, None, FakeSession(), FakeSession(), 'A', 'run', {}, sleep=lambda s: None)


def test_session_reports_activity_at_most_once_a_minute(monkeypatch):
    import httpx
    from research.layer34 import run_l34u
    posted = []

    class FakeBank:
        def post(self, path, **kwargs):
            posted.append(path)
            return httpx.Response(200, json={}, request=httpx.Request('POST', 'http://127.0.0.1' + path))
    monkeypatch.setenv('L34_TEST_TOKEN', 'synthetic')
    session = run_l34u.Session('TEST')
    clock = iter([100.0, 100.0, 130.0, 161.0, 161.0])
    monkeypatch.setattr(run_l34u.time, 'monotonic', lambda: next(clock))
    session.alive(FakeBank())
    session.alive(FakeBank())
    session.alive(FakeBank())
    assert posted == ['/api/auth/activity', '/api/auth/activity']
