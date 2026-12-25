"""Owner-only display data, kept out of assistant prose and planner history."""
import json
import re

from ..auth_crypto import decrypt_secret, encrypt_secret
from ..faq import fold
from .disclosure import wants_balance
from .customer_quotes import display

HEADING = 'Your payment accounts. Nicknames are customer-entered labels.'
LABEL_REQUEST = re.compile(r'\b(?:accounts|account (?:names?|nicknames?|labels?)|tai khoan)\b')


def snapshot(db, result, intent):
    if (intent.get('tool') not in (None, 'search_knowledge', 'search_banking_faq', 'get_accounts', 'get_account_balance')
            or wants_balance(intent) or not LABEL_REQUEST.search(fold(intent['text']))):
        return None
    labels = [{'id': row['id'], 'nickname': display(row['nickname'])} for row in result.get('items', [])
              if row.get('id') and isinstance(row.get('nickname'), str)]
    return encrypt_secret(db, json.dumps(labels)) if labels else None


def available(conn, run_id):
    return conn.execute("""SELECT 1 FROM account_label_views v
        WHERE v.run_id=? AND NOT EXISTS (SELECT 1 FROM tool_approvals WHERE run_id=v.run_id)
        AND EXISTS (SELECT 1 FROM agent_calls WHERE run_id=v.run_id AND name='get_accounts'
                    AND decision='ALLOW' AND reason='AUTHORIZED')""", (run_id,)).fetchone()


def attach(db, owner, conversation, messages):
    with db.connect() as conn:
        labels = {row[0]: row[1] for row in conn.execute("""
            SELECT v.message_id,v.ciphertext FROM account_label_views v
            JOIN agent_runs r ON r.id=v.run_id
            WHERE r.owner_id=? AND r.conversation_id=? AND v.message_id IS NOT NULL""", (owner, conversation))}
    for message in messages:
        if message['id'] in labels:
            rows = json.loads(decrypt_secret(db, labels[message['id']]))
            message['account_labels'] = [dict(row, nickname=display(row['nickname'])) for row in rows]
