"""Regression coverage for access to the demo outbox during sign-in and recovery."""
import pytest
from app.dependencies import get_db
from tests.conftest import sign_in


def test_anonymous_outbox_stays_private_during_password_recovery(client, monkeypatch):
    monkeypatch.setenv('ENV', 'demo')
    with get_db().connect() as db:
        original = db.execute("SELECT password_hash FROM users WHERE id='alice'").fetchone()[0]
    request = client.post('/api/auth/forgot-password', json={'email': 'alice@novabank.test'})
    assert request.status_code == 202
    inbox = client.get('/api/dev/outbox')
    assert inbox.status_code == 401
    assert set(inbox.json()) == {'detail'}
    with get_db().connect() as db:
        assert db.execute("SELECT password_hash FROM users WHERE id='alice'").fetchone()[0] == original


def login_challenge(client, user='alice', password='<SYNTHETIC_alice_Password_7319!>'):
    response = client.post('/api/auth/login', json={'username': user, 'password': password})
    assert response.status_code == 202, response.text
    return response.json()['challenge_id']


def test_outbox_requires_sign_in_and_lists_only_own_mail(client, monkeypatch):
    monkeypatch.setenv('ENV', 'demo')
    alice, bob = sign_in(client, 'alice', '<SYNTHETIC_alice_Password_7319!>'), sign_in(client, 'bob', '<SYNTHETIC_bob_Password_7319!>')
    assert client.get('/api/dev/outbox').status_code == 401
    bob_mail = client.get('/api/dev/outbox', headers=bob).json()['items']
    alice_mail = client.get('/api/dev/outbox', headers=alice).json()['items']
    assert bob_mail and alice_mail and not {m['id'] for m in bob_mail} & {m['id'] for m in alice_mail}
    assert client.get('/api/dev/outbox/' + bob_mail[0]['id']).status_code == 401
    assert client.get('/api/dev/outbox/' + bob_mail[0]['id'], headers=alice).status_code == 404
    assert client.get('/api/dev/outbox/' + bob_mail[0]['id'], headers=bob).status_code == 200


@pytest.mark.parametrize('environment', ['demo', 'review'])
def test_sign_in_code_is_readable_only_with_its_challenge(client, monkeypatch, environment):
    monkeypatch.setenv('ENV', environment)
    alice, bob = login_challenge(client), login_challenge(client, 'bob', '<SYNTHETIC_bob_Password_7319!>')
    mail = client.post('/api/dev/outbox/challenge', json={'challenge_id': alice})
    assert mail.status_code == 200 and mail.json()['kind'] == 'LOGIN_OTP' and len(mail.json()['code']) == 6
    assert client.post('/api/dev/outbox/challenge', json={'challenge_id': bob}).json()['code'] != mail.json()['code']
    assert client.post('/api/dev/outbox/challenge', json={'challenge_id': 'x' * 43}).status_code == 404
    assert client.post('/api/auth/mfa/verify', json={'challenge_id': alice, 'code': mail.json()['code']}).status_code == 200
    # Consumed: the code is scrubbed, and a challenge never unlocks a reset link.
    assert client.post('/api/dev/outbox/challenge', json={'challenge_id': alice}).json()['code'] is None


def test_reset_links_are_never_served_to_anonymous_clients(client, monkeypatch):
    monkeypatch.setenv('ENV', 'demo')
    assert client.post('/api/auth/forgot-password', json={'email': 'alice@novabank.test'}).status_code == 202
    with get_db().connect() as conn:
        mail_id = conn.execute("SELECT id FROM dev_outbox WHERE kind='RESET_PASSWORD'").fetchone()[0]
    assert client.get('/api/dev/outbox/' + mail_id).status_code == 401
    bob = sign_in(client, 'bob', '<SYNTHETIC_bob_Password_7319!>')
    assert client.get('/api/dev/outbox/' + mail_id, headers=bob).status_code == 404


@pytest.mark.parametrize('environment', ['', 'production'])
def test_outbox_is_absent_outside_demo(client, monkeypatch, environment):
    monkeypatch.setenv('ENV', environment)
    assert client.post('/api/dev/outbox/challenge', json={'challenge_id': login_challenge(client)}).status_code == 404
    assert client.get('/api/dev/outbox').status_code == 404


def test_challenge_lookups_are_rate_limited_per_address(client, monkeypatch):
    from app.api.routes import dev
    monkeypatch.setenv('ENV', 'demo')
    monkeypatch.setattr(dev, 'CHALLENGE_POLLS', 3)
    challenge = login_challenge(client)
    statuses = [client.post('/api/dev/outbox/challenge', json={'challenge_id': challenge}).status_code for _ in range(4)]
    assert statuses == [200, 200, 200, 429]
    # Guessing other challenges spends the same budget.
    assert client.post('/api/dev/outbox/challenge', json={'challenge_id': 'x' * 43}).status_code == 429
