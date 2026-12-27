"""Append-only evidence and optional environment-keyed sealing for existing databases."""
import argparse
import hashlib
import hmac
from itertools import zip_longest
import json
import os
import sqlite3
from pathlib import Path

LEGACY_STREAMS = ('security_events', 'banking_audit')
STREAMS = (*LEGACY_STREAMS, 'audit_metadata', 'login_attempts', 'identity_audit')
IMMUTABLE = ('security_events', 'identity_audit', 'login_attempts', 'savings_events')
GENESIS = '0' * 64


def mac(key, stream, previous, *values):
    payload = json.dumps([1, stream, previous, list(values)], ensure_ascii=False,
                         separators=(',', ':'), allow_nan=False).encode()
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def register(conn):
    key = os.environ.get('AUDIT_HMAC_KEY', '').encode()
    def sign(stream, previous, *values):
        if not key:
            raise ValueError('AUDIT_HMAC_KEY is required for a sealed database')
        return mac(key, stream, previous, *values)
    conn.create_function('evidence_mac', -1, sign)


def initialize(conn):
    # Hold the write lock from verification through the creation of new baselines.
    if not conn.in_transaction:
        conn.execute('BEGIN IMMEDIATE')
    key = os.environ.get('AUDIT_HMAC_KEY', '').encode()
    sealed = has_links(conn)
    streams = STREAMS
    if sealed:
        if not key:
            raise RuntimeError('AUDIT_HMAC_KEY is required to start with a sealed audit database')
        try:
            triggers = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'")}
            installed = {table for table in STREAMS if f'seal_{table}' in triggers}
            linked = {row[0] for row in conn.execute('SELECT DISTINCT stream FROM evidence_links')}
            if installed == set(STREAMS) and linked <= installed:
                verify(conn, key)
                streams = ()
            elif installed == set(LEGACY_STREAMS) and linked <= installed:
                _verify_streams(conn, key, LEGACY_STREAMS)
                streams = STREAMS[len(LEGACY_STREAMS):]
            else:
                raise ValueError('Incomplete audit stream schema')
        except (ValueError, TypeError, sqlite3.Error):
            raise RuntimeError('Sealed audit verification failed at startup. Check AUDIT_HMAC_KEY and audit integrity.') from None

    for table in IMMUTABLE:
        for operation in ('UPDATE', 'DELETE'):
            conn.execute(f"""CREATE TRIGGER IF NOT EXISTS evidence_{table}_{operation}
                BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END""")
        conn.execute(f"""CREATE TRIGGER IF NOT EXISTS evidence_{table}_duplicate BEFORE INSERT ON {table}
            WHEN EXISTS(SELECT 1 FROM {table} WHERE id=NEW.id) BEGIN SELECT RAISE(IGNORE); END""")
    if not key:
        return
    if not sealed:
        conn.execute('CREATE TABLE evidence_links(stream TEXT, seq INTEGER, record_id TEXT NOT NULL, tag TEXT NOT NULL, '
                     'PRIMARY KEY(stream,seq), UNIQUE(stream,record_id))')
    for table in streams:
        previous = GENESIS
        for index,row in enumerate(conn.execute(f'SELECT * FROM {table} ORDER BY rowid'),1):
            previous = mac(key, table, previous, *row)
            conn.execute('INSERT INTO evidence_links VALUES(?,?,?,?)',(table,index,row[0],previous))
        cols = ', '.join('NEW."'+c[1]+'"' for c in conn.execute(f'PRAGMA table_info({table})'))
        conn.execute(f"""CREATE TRIGGER seal_{table} AFTER INSERT ON {table} BEGIN
            INSERT INTO evidence_links SELECT '{table}',COALESCE((SELECT MAX(seq) FROM evidence_links WHERE stream='{table}'),0)+1,
            NEW.id,evidence_mac('{table}',COALESCE((SELECT tag FROM evidence_links WHERE stream='{table}' ORDER BY seq DESC LIMIT 1),'{GENESIS}'),{cols}); END""")
    for op in ('UPDATE','DELETE'):
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS sealed_{op} BEFORE {op} ON evidence_links BEGIN SELECT RAISE(ABORT,'Immutable chain'); END")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS sealed_replace BEFORE INSERT ON evidence_links WHEN EXISTS(
        SELECT 1 FROM evidence_links WHERE stream=NEW.stream AND (seq=NEW.seq OR record_id=NEW.record_id))
        BEGIN SELECT RAISE(ABORT,'Duplicate evidence link'); END""")


def has_links(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence_links'").fetchone() is not None


def verify(conn, key, checkpoint=None):
    if not key or not has_links(conn):
        raise ValueError('Database is unsealed or AUDIT_HMAC_KEY is unavailable')
    return _verify_streams(conn, key, STREAMS, checkpoint)


def _verify_streams(conn, key, streams, checkpoint=None):
    result = {}
    for table in streams:
        previous = GENESIS
        count = 0
        rows = conn.execute(f'SELECT * FROM {table} ORDER BY rowid')
        links = conn.execute('SELECT seq,record_id,tag FROM evidence_links WHERE stream=? ORDER BY seq',(table,))
        pinned = (checkpoint or {}).get(table)
        for count,(row,link) in enumerate(zip_longest(rows,links),1):
            record = row[0] if row else link[1]
            if row is None or link is None or link[0]!=count or link[1]!=record:
                raise ValueError(f'{table} record {record} at sequence {count}: missing or reordered')
            previous = mac(key,table,previous,*row)
            tag = link[2]
            if (not isinstance(tag, str) or not tag.isascii() or not hmac.compare_digest(previous, tag)
                    or (pinned and count == pinned[0] and previous != pinned[1])):
                raise ValueError(f'{table} record {record} at sequence {count}: verification failed')
        if pinned and count<pinned[0]:
            raise ValueError(f'{table}: missing record at sequence {count+1}')
        result[table] = [count,previous]
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify sealed logs and print a checkpoint for independent storage.')
    parser.add_argument('database',type=Path)
    parser.add_argument('--checkpoint',type=Path)
    args = parser.parse_args()
    try:
        with sqlite3.connect(args.database.resolve().as_uri()+'?mode=ro',uri=True) as db:
            db.execute('BEGIN')
            expected=json.loads(args.checkpoint.read_text(encoding='utf8')) if args.checkpoint else None
            print(json.dumps(verify(db,os.environ.get('AUDIT_HMAC_KEY','').encode(),expected)))
    except (ValueError,sqlite3.Error) as error:
        parser.exit(1,str(error)+'\n')
