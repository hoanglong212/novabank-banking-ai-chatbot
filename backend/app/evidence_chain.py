"""Append-only evidence and optional environment-keyed sealing for existing databases."""
import argparse
import hashlib
import hmac
import json
import os
import sqlite3
from pathlib import Path

STREAMS = ('security_events', 'banking_audit')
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
    for table in IMMUTABLE:
        for operation in ('UPDATE', 'DELETE'):
            conn.execute(f"""CREATE TRIGGER IF NOT EXISTS evidence_{table}_{operation}
                BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END""")
        conn.execute(f"""CREATE TRIGGER IF NOT EXISTS evidence_{table}_duplicate BEFORE INSERT ON {table}
            WHEN EXISTS(SELECT 1 FROM {table} WHERE id=NEW.id) BEGIN SELECT RAISE(IGNORE); END""")
    key = os.environ.get('AUDIT_HMAC_KEY', '').encode()
    if not key:
        return
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='evidence_links'").fetchone():
        return
    # Acquire the write lock before taking a baseline of the legacy rows.
    if not conn.in_transaction:
        conn.execute('BEGIN IMMEDIATE')
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='evidence_links'").fetchone():
        return
    conn.execute('CREATE TABLE evidence_links(stream TEXT, seq INTEGER, record_id TEXT NOT NULL, tag TEXT NOT NULL, '
                 'PRIMARY KEY(stream,seq), UNIQUE(stream,record_id))')
    for table in STREAMS:
        previous = GENESIS
        for index,row in enumerate(conn.execute(f'SELECT * FROM {table} ORDER BY rowid'),1):
            previous = mac(key, table, previous, *row)
            conn.execute('INSERT INTO evidence_links VALUES(?,?,?,?)',(table,index,row[0],previous))
        cols = ', '.join('NEW."'+c[1]+'"' for c in conn.execute(f'PRAGMA table_info({table})'))
        conn.execute(f"""CREATE TRIGGER seal_{table} AFTER INSERT ON {table} BEGIN
            INSERT INTO evidence_links SELECT '{table}',COALESCE((SELECT MAX(seq) FROM evidence_links WHERE stream='{table}'),0)+1,
            NEW.id,evidence_mac('{table}',COALESCE((SELECT tag FROM evidence_links WHERE stream='{table}' ORDER BY seq DESC LIMIT 1),'{GENESIS}'),{cols}); END""")
    for op in ('UPDATE','DELETE'):
        conn.execute(f"CREATE TRIGGER sealed_{op} BEFORE {op} ON evidence_links BEGIN SELECT RAISE(ABORT,'Immutable chain'); END")
    conn.execute("""CREATE TRIGGER sealed_replace BEFORE INSERT ON evidence_links WHEN EXISTS(
        SELECT 1 FROM evidence_links WHERE stream=NEW.stream AND (seq=NEW.seq OR record_id=NEW.record_id))
        BEGIN SELECT RAISE(ABORT,'Duplicate evidence link'); END""")


def verify(conn, key, checkpoint=None):
    if not key or not conn.execute("SELECT 1 FROM sqlite_master WHERE name='evidence_links'").fetchone():
        raise ValueError('Database is unsealed or AUDIT_HMAC_KEY is unavailable')
    result = {}
    for table in STREAMS:
        previous = GENESIS
        count = 0
        rows = conn.execute(f'SELECT * FROM {table} ORDER BY rowid')
        links = conn.execute('SELECT seq,record_id,tag FROM evidence_links WHERE stream=? ORDER BY seq',(table,))
        from itertools import zip_longest
        pinned = (checkpoint or {}).get(table)
        for count,(row,link) in enumerate(zip_longest(rows,links),1):
            record = row[0] if row else link[1]
            if row is None or link is None or link[0]!=count or link[1]!=record:
                raise ValueError(f'{table} record {record} at sequence {count}: missing or reordered')
            previous = mac(key,table,previous,*row)
            if not hmac.compare_digest(previous,link[2]) or (pinned and count==pinned[0] and previous!=pinned[1]):
                raise ValueError(f'{table} record {record} at sequence {count}: verification failed')
        if pinned and count<pinned[0]:
            raise ValueError(f'{table}: missing record at sequence {count+1}')
        result[table] = [count,previous]
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify both logs and print a checkpoint for independent storage.')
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
