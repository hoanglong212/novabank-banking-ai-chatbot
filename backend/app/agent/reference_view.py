"""Owner-only, quoted source text. References never expand inside planner prose."""
import json
import re
import secrets

from ..auth_crypto import decrypt_secret, encrypt_secret
from .field_trust import PLANNER_FIELDS
from .guard import redact_secrets

TOKEN = re.compile(r'<REF_[A-P]{16}>', re.I)
KEY_BYTES = str.maketrans('0123456789abcdef', 'ABCDEFGHIJKLMNOP')


def project(tool, payload, vault, owner_accounts, originals=None):
    fields = PLANNER_FIELDS.get(tool, ())

    def replace(value, original):
        if isinstance(value, list):
            rows = original if isinstance(original, list) and len(original) == len(value) else value
            return [replace(item, row) for item, row in zip(value, rows)]
        if isinstance(value, dict):
            raw = original if isinstance(original, dict) else {}
            return {key: reference(raw.get(key, child)) if key in fields and isinstance(child, (str, dict, list))
                    else replace(child, raw.get(key)) for key, child in value.items()}
        return value

    def reference(value):
        value = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        clean = redact_secrets(value)[0]
        clean = re.sub(r'\bACC-[A-Z0-9]+(?:-[A-Z0-9]+)*\b',
                       lambda match: match[0] if match[0].upper() in owner_accounts else '[private account]',
                       clean, flags=re.I)
        clean = re.sub(r'(?<!\d)(?:\d[ -]?){15,18}\d(?!\d)', '[private number]', clean)
        token = '<REF_' + secrets.token_hex(8).translate(KEY_BYTES) + '>'
        vault.real[token] = clean[:2000]
        return token

    return replace(payload, originals)


def prose(answer):
    return TOKEN.sub('the quoted bank data', answer)


def selected(answer, vault):
    return [vault.real[token] for token in dict.fromkeys(token.upper() for token in TOKEN.findall(answer))
            if token in vault.real and vault.real[token].strip()][:12]


def initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS agent_reference_views (
        message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
        ciphertext TEXT NOT NULL)""")


def save(conn, db, message, values):
    conn.execute('INSERT INTO agent_reference_views VALUES (?,?)',
                 (message['id'], encrypt_secret(db, json.dumps(values, ensure_ascii=False))))
    message['bank_references'] = values


def attach(db, owner, conversation, messages):
    with db.connect() as conn:
        views = dict(conn.execute("""
            SELECT v.message_id,v.ciphertext FROM agent_reference_views v
            JOIN messages m ON m.id=v.message_id JOIN conversations c ON c.id=m.conversation_id
            WHERE c.owner_id=? AND c.id=?""", (owner, conversation)))
    for message in messages:
        if message['id'] in views:
            message['bank_references'] = json.loads(decrypt_secret(db, views[message['id']]))
