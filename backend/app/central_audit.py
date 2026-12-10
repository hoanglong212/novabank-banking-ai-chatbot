"""Append-only banking audit. Legacy eight-column inserts keep their original contract."""
import uuid
from .request_context import source_ip


def initialize(conn, stamp):
    if conn.execute('SELECT 1 FROM schema_migrations WHERE version=25').fetchone():
        return
    conn.execute("""CREATE TABLE audit_metadata (
        id TEXT PRIMARY KEY REFERENCES banking_audit(id), ip TEXT NOT NULL, outcome TEXT NOT NULL,
        run_id TEXT, tool TEXT, rule_id TEXT)""")
    conn.execute("""CREATE VIEW central_audit AS SELECT b.*, b.rowid AS sequence,
        COALESCE(m.ip,'unavailable') AS ip,
        COALESCE(m.outcome,CASE WHEN b.action='BENEFICIARY_LOOKUP' THEN b.reason_code
            WHEN b.action LIKE '%FAILED' OR b.action LIKE '%REJECTED' THEN 'FAILURE'
            ELSE 'RECORDED' END) AS outcome,
        m.run_id,m.tool,m.rule_id FROM banking_audit b LEFT JOIN audit_metadata m ON m.id=b.id""")
    for table in ('banking_audit', 'audit_metadata'):
        for operation in ('UPDATE', 'DELETE'):
            conn.execute(f"""CREATE TRIGGER immutable_{table}_{operation} BEFORE {operation} ON {table}
                BEGIN SELECT RAISE(ABORT,'Audit records are append-only'); END""")
        conn.execute(f"""CREATE TRIGGER immutable_{table}_replace BEFORE INSERT ON {table}
            WHEN EXISTS(SELECT 1 FROM {table} WHERE id=NEW.id)
            BEGIN SELECT RAISE(ABORT,'Audit records are append-only'); END""")
    conn.execute("CREATE TABLE scanner_health (id INTEGER PRIMARY KEY CHECK (id=1), available INTEGER NOT NULL)")
    conn.execute('INSERT INTO schema_migrations VALUES (25,?)', (stamp,))


def admin_response(scope, status):
    import jwt
    from .auth import session_claims
    from .database import now
    from .dependencies import get_db
    from .identity import transaction
    actor = 'anonymous'
    auth = dict(scope['headers']).get(b'authorization', b'')
    if auth.startswith(b'Bearer '):
        try:
            actor = session_claims(auth[7:])['sub']
        except jwt.InvalidTokenError:
            pass
    template = getattr(scope.get('route'), 'path', '/api/admin')
    target = next(iter(scope.get('path_params', {}).values()), template)
    with transaction(get_db()) as conn:
        append(conn, actor, 'ADMIN_' + scope['method'], str(target)[:128], template, now(),
               ip=(scope.get('client') or ('unknown',))[0], outcome='HTTP_' + str(status))


def append(conn, actor, action, target, reason, stamp, *, outcome, ip=None,
           before=None, after=None, run_id=None, tool=None, rule_id=None):
    event = uuid.uuid4().hex
    conn.execute('INSERT INTO banking_audit VALUES (?,?,?,?,?,?,?,?)',
                 (event, actor, action, target, reason, before, after, stamp))
    conn.execute('INSERT INTO audit_metadata VALUES (?,?,?,?,?,?)',
                 (event, ip or source_ip.get(), outcome, run_id, tool, rule_id))
