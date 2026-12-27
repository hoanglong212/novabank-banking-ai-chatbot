import sqlite3

import pytest

from app import evidence_chain
from app.agent.guard import inspect_direct_prompt, redact_secrets


def test_chain_seals_existing_rows_and_appends_atomically(monkeypatch):
    conn = sqlite3.connect(':memory:')
    for table in set(evidence_chain.IMMUTABLE + evidence_chain.STREAMS):
        conn.execute(f'CREATE TABLE {table}(id TEXT PRIMARY KEY, data TEXT)')
        conn.execute(f'INSERT INTO {table} VALUES(?,?)', ('old', 'before migration'))
    monkeypatch.setenv('AUDIT_HMAC_KEY', 'disposable-test-key')
    evidence_chain.register(conn)
    evidence_chain.initialize(conn)
    conn.execute("INSERT INTO security_events VALUES('new','after migration')")
    heads = evidence_chain.verify(conn, b'disposable-test-key')
    assert heads['security_events'][0] == 2
    conn.commit()
    for op in ("UPDATE security_events SET data='changed'", 'DELETE FROM security_events'):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(op)
    with pytest.raises(ValueError, match='security_events record old'):
        evidence_chain.verify(conn, b'another-key')


def test_plain_language_codes_are_removed_but_references_and_amounts_survive():
    sample = 'my code is ' + '582761'
    assert inspect_direct_prompt(sample).reason == 'SECRET_REDACTED'
    assert '582761' not in redact_secrets(sample)[0]
    for ordinary in ('The price is 582761 VND.', 'Order reference 582761', 'Review 2030-08-12'):
        assert not redact_secrets(ordinary)[1]
