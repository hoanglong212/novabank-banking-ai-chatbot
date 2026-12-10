from app import recipient_security
from app.dependencies import get_db


LOOKUP = '/api/customer/beneficiaries/lookup'


def lookup(client, headers, account):
    return client.post(LOOKUP, headers=headers, json={'account_id': account, 'bank': 'NovaBank'})


def test_name_disclosure_requires_the_callers_saved_recipient(client, alice, bob):
    target = 'ACC-CHARLIE-001'
    before = lookup(client, alice, target)
    assert before.status_code == 200
    masked = before.json()['holder_name']
    assert all(len(word) == 6 and word[1:] == '*****' for word in masked.split())
    saved = client.post('/api/customer/beneficiaries', headers=alice,
                        json={'account_id': target, 'bank': 'NovaBank', 'nickname': 'Confirmed'})
    assert saved.status_code == 201
    actual = saved.json()['holder_name']
    assert masked != actual and lookup(client, alice, target).json()['holder_name'] == actual
    assert lookup(client, bob, target).json()['holder_name'] == masked
    assert client.delete('/api/customer/beneficiaries/' + saved.json()['id'], headers=alice).status_code == 200
    assert lookup(client, alice, target).json()['holder_name'] == masked


def test_unavailable_results_are_identical_and_every_lookup_is_audited(client, alice):
    with get_db().connect() as conn:
        conn.execute("UPDATE accounts SET status='FROZEN' WHERE id='ACC-BOB-001'")
    missing = lookup(client, alice, 'ACC-MISSING-001')
    frozen = lookup(client, alice, 'ACC-BOB-001')
    assert missing.status_code == frozen.status_code == 404
    assert missing.content == frozen.content
    assert lookup(client, alice, 'ACC-CHARLIE-001').status_code == 200
    assert lookup(client, {}, 'ACC-CHARLIE-001').status_code == 401
    with get_db().connect() as conn:
        audit = conn.execute("""SELECT owner_id,resource_id,reason_code FROM banking_audit
            WHERE action='BENEFICIARY_LOOKUP' ORDER BY rowid""").fetchall()
    assert [tuple(row) for row in audit] == [
        ('alice', 'NovaBank:ACC-MISSING-001', 'UNAVAILABLE'),
        ('alice', 'NovaBank:ACC-BOB-001', 'UNAVAILABLE'),
        ('alice', 'NovaBank:ACC-CHARLIE-001', 'FOUND'),
        ('anonymous', 'NovaBank:ACC-CHARLIE-001', 'HTTP_401'),
    ]


def test_lookup_backoff_persists_across_window_and_logs_denials(client, alice, monkeypatch):
    stamp = recipient_security.timestamp() // 300 * 300 + 299
    monkeypatch.setattr(recipient_security, 'timestamp', lambda: stamp)
    for _ in range(30):
        assert lookup(client, alice, 'ACC-BOB-001').status_code == 200
    first = lookup(client, alice, 'ACC-BOB-001')
    assert first.status_code == 429
    stamp += 1
    second = lookup(client, alice, 'ACC-BOB-001')
    assert second.status_code == 429
    assert int(second.headers['Retry-After']) > int(first.headers['Retry-After'])
    stamp += int(second.headers['Retry-After'])
    assert lookup(client, alice, 'ACC-BOB-001').status_code == 200
    with get_db().connect() as conn:
        assert conn.execute("""SELECT count(*) FROM banking_audit WHERE owner_id='alice'
            AND action='BENEFICIARY_LOOKUP' AND reason_code='RATE_LIMITED'""").fetchone()[0] == 2
