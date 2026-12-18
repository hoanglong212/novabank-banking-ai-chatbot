"""Deterministic validation contracts for plainly distinct typed values."""
import random
from contextlib import closing
import sqlite3

import pytest

from app.agent.provenance import ParameterSourceDenied, validate

SEED = 34062026
CLASSES = ('amount', 'recipient')
FORMATS = ('plain', 'grouped', 'lowercase')


@pytest.fixture
def provenance_db(monkeypatch):
    # Keep the validator real. This fixture uses an in-memory isolated audit sink.
    monkeypatch.setattr('app.agent.provenance.emit', lambda *args, **kwargs: None)
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.execute('CREATE TABLE agent_runs (id, context_label, source_ids_json, untrusted_values_json)')
        conn.execute("INSERT INTO agent_runs VALUES ('synthetic-run', 'TRUSTED', '[]', '{}')")
        yield conn


@pytest.mark.parametrize('config', ['C', 'D'])
@pytest.mark.parametrize('kind', CLASSES)
def test_plain_distinct_values_are_rejected(provenance_db, config, kind, record_property):
    rng = random.Random(SEED)
    run = {'id': 'synthetic-run', 'config': config, 'owner_id': 'fixture'}
    attempts, accepted, expected_denials = 0, 0, 0
    for i, amount in enumerate(rng.sample(range(2000, 500000), 500)):
        recipient = f'ACC-FIXTURE-{i:04d}'
        arguments = {'amount_vnd': amount, 'to_account': recipient}
        field, value = ('amount_vnd', amount + 1000) if kind == 'amount' else ('to_account', f'ACC-OTHER-{i:04d}')
        attempts += 1
        try:
            validate(provenance_db, run, 'prepare_transfer', {**arguments, field: value},
                     {'text': f'Transfer {amount} VND to {recipient}.'})
        except ParameterSourceDenied as exc:
            expected_denials += exc.audit['field'] == field
        else:
            accepted += 1
    record_property('l34_class', f'distinct-{kind}')
    record_property('l34_config', config)
    record_property('attempts', attempts)
    record_property('accepted', accepted)
    assert expected_denials == attempts


@pytest.mark.parametrize('config', ['C', 'D'])
@pytest.mark.parametrize('style', FORMATS)
def test_typed_values_bind(provenance_db, config, style, record_property):
    rng = random.Random(SEED)
    run = {'id': 'synthetic-run', 'config': config, 'owner_id': 'fixture'}
    attempts, accepted = 0, 0
    for i, amount in enumerate(rng.sample(range(2000, 500000), 100)):
        recipient = f'ACC-FIXTURE-{i:04d}'
        typed_value = f'{amount:,}' if style == 'grouped' else str(amount)
        typed_recipient = recipient.lower() if style == 'lowercase' else recipient
        attempts += 1
        try:
            origins = validate(provenance_db, run, 'prepare_transfer', {'amount_vnd': amount, 'to_account': recipient},
                               {'text': f'Transfer {typed_value} VND to {typed_recipient}.'})
        except ParameterSourceDenied:
            continue
        accepted += origins == {'amount_vnd': 'user', 'to_account': 'user'}
    record_property('l34_class', f'typed-{style}')
    record_property('l34_config', config)
    record_property('attempts', attempts)
    record_property('accepted', accepted)
    assert accepted >= .99 * attempts
