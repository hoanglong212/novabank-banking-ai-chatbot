"""Small persistent-job worker; no extra service/dependency required."""
import asyncio
import logging
from .config import setting
from .database import now
from .identity import timestamp, transaction
from . import gmail
from .action_security import notify
from .ledger import reconcile
from .settlement import process_due

log = logging.getLogger('novabank.worker')


def maintenance(db):
    settled = process_due(db)
    today = now()[:10]
    with db.connect() as conn:
        latest = conn.execute('SELECT created_at FROM reconciliation_runs ORDER BY rowid DESC LIMIT 1').fetchone()
    if not latest or latest[0][:10] != today:
        result = reconcile(db)
        if not result['balanced']:
            with transaction(db) as conn:
                for row in conn.execute("SELECT id FROM users WHERE role IN ('admin','operations') AND status='ACTIVE'").fetchall():
                    notify(conn, row[0], 'RECONCILIATION', 'Ledger reconciliation requires attention',
                           'Open Operations and review the mismatch report.', now(), result['id'], dedupe='reconcile:' + result['id'] + ':' + row[0])
    with transaction(db) as conn:
        for row in conn.execute("SELECT * FROM bills WHERE status='UNPAID' AND saved=1 AND due_date<=date(?,'+3 days')", (today,)).fetchall():
            notify(conn, row['owner_id'], 'BILL', 'Bill due soon', f'{row["provider"]}: {row["amount_vnd"]:,} VND due {row["due_date"]}.', now(), row['id'], dedupe='bill-due:' + row['id'])
        conn.execute('UPDATE dev_outbox SET secret_text=NULL,action_path=NULL WHERE expires_at IS NOT NULL AND expires_at<=unixepoch()')
        conn.execute("UPDATE action_challenges SET payload_json='{}',otp_hash='' WHERE expires_at<=unixepoch() AND consumed_at IS NULL")
        from .risk.cases import finish
        from .security_events import emit
        for row in conn.execute("SELECT id FROM agent_runs WHERE expires_at<=unixepoch() AND status IN ('READY','RUNNING')").fetchall():
            finish(conn, row['id'])
            emit(conn, 'run_halted', run_id=row['id'], reason='EXPIRED', event_id='halt:' + row['id'])
            conn.execute("UPDATE tool_approvals SET status='REJECTED',response_json=? WHERE run_id=? AND status='PENDING'", ('{"reason":"RUN_EXPIRED"}', row['id']))
        conn.execute("UPDATE agent_runs SET status='EXPIRED',bound_request_json='{}',vault_json='{}' WHERE expires_at<=unixepoch() AND status IN ('READY','RUNNING')")
    return settled


def send_pending_verification(db):
    if not gmail.configured():
        return
    with transaction(db) as conn:
        stamp = timestamp()
        conn.execute('''DELETE FROM verification_mail_queue WHERE message_id IN (
            SELECT id FROM dev_outbox WHERE action_path IS NULL OR expires_at<=?)''', (stamp,))
        mail = conn.execute('''SELECT d.id,d.recipient,d.action_path,q.attempts
            FROM verification_mail_queue q JOIN dev_outbox d ON d.id=q.message_id
            WHERE q.next_attempt<=? AND q.attempts<4 AND d.kind='VERIFY_EMAIL'
            ORDER BY q.next_attempt LIMIT 1''', (stamp,)).fetchone()
        if not mail:
            return
        # Reserve the message before releasing SQLite for network I/O.
        conn.execute('UPDATE verification_mail_queue SET attempts=attempts+1,next_attempt=? WHERE message_id=?',
                     (stamp + 90 * 2 ** mail['attempts'], mail['id']))
    try:
        origin = setting('BANKING_API_URL', 'http://127.0.0.1:8080')
        gmail.send_verification(mail['recipient'], mail['action_path'], origin)
    except (OSError, ValueError) as exc:
        log.warning('Verification mail attempt %s failed (%s)', mail['attempts'] + 1, type(exc).__name__)
        return
    with transaction(db) as conn:
        conn.execute('DELETE FROM verification_mail_queue WHERE message_id=?', (mail['id'],))
        conn.execute('UPDATE dev_outbox SET action_path=NULL WHERE id=?', (mail['id'],))


async def loop(db):
    while True:
        try:
            await asyncio.to_thread(maintenance, db)
            await asyncio.to_thread(send_pending_verification, db)
        except Exception:
            log.exception('bank_worker_failed')
        await asyncio.sleep(2)
