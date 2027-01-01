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
    answer = re.sub(r'\bfrom ' + TOKEN.pattern, 'from sender', answer, flags=re.I)
    answer = re.sub(r'\bto ' + TOKEN.pattern, 'to recipient', answer, flags=re.I)
    answer = re.sub(r' ·[ \t]*(?=[.!?]?$)', '', TOKEN.sub('', answer), flags=re.M)
    return '\n'.join(re.sub(r':\s*· ', ': ', re.sub(r' · +· ', ' · ', line)).rstrip() for line in answer.split('\n'))


def selected(answer, vault):
    return [vault.real[token] for token in dict.fromkeys(token.upper() for token in TOKEN.findall(answer))
            if token in vault.real and vault.real[token].strip()][:12]


def current_guidance(conn, document_id, excerpt):
    """Pin the retrieved passage to the current approved text inside the finish transaction."""
    row = conn.execute("""SELECT title,content FROM knowledge_documents
        WHERE id=? AND status='PUBLISHED' AND trust_level='approved'""", (document_id,)).fetchone()
    return bool(row and excerpt and excerpt in (row['title'] + '\n' + row['content']))


def customer_items(conn, run_id, answer, vault):
    from .customer_quotes import display

    tokens = dict.fromkeys(t.upper() for t in TOKEN.findall(answer))
    items = {t: {'kind': 'record', 'text': display(vault.real[t])}
             for t in tokens if t in vault.real and vault.real[t].strip()}
    if not items:
        return []
    for name, payload in conn.execute("""SELECT name,result_json FROM agent_calls
            WHERE run_id=? AND decision='ALLOW' AND name IN ('search_knowledge','get_cards','get_beneficiaries')""", (run_id,)):
        result = json.loads(payload)
        if name == 'search_knowledge':
            for source in result.get('sources', []):
                token = source.get('text') or source.get('excerpt')
                key = source.get('document_id')
                if token in items and current_guidance(conn, key, vault.real[token]):
                    items[token] = {'kind': 'guidance', 'document_id': key, 'text': vault.real[token]}
        elif name == 'get_beneficiaries':
            for index, row in enumerate(result.get('items', []), 1):
                for key, label in (('holder_name', 'Name'), ('nickname', 'Nickname'), ('bank', 'Bank')):
                    token = row.get(key)
                    if isinstance(token, str) and token in items:
                        items[token]['label'] = f'Saved recipient {index} · {label}'
        else:
            for card in result.get('items', []):
                for purchase in card.get('transactions', []):
                    token = purchase.get('merchant')
                    if purchase.get('kind') == 'CARD_PURCHASE' and token in items:
                        items[token]['text'] = display(vault.real[token], merchant=True)
    return list(items.values())[:12]


def initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS agent_reference_views (
        message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
        ciphertext TEXT NOT NULL)""")

    conn.execute("""CREATE TABLE IF NOT EXISTS customer_ticket_read_items (
        call_id TEXT NOT NULL REFERENCES agent_calls(id) ON DELETE CASCADE,
        item_index INTEGER NOT NULL, ticket_id TEXT NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
        PRIMARY KEY(call_id,item_index))""")


def save_ticket_ids(conn, call_id, owner, rows):
    # Record only the bank-owned keys, in the order of this screened tool result.
    conn.executemany("""INSERT INTO customer_ticket_read_items(call_id,item_index,ticket_id)
        SELECT ?,?,id FROM support_tickets WHERE owner_id=? AND id=?""",
        ((call_id, index, owner, row['id']) for index, row in enumerate(rows)))


def save(conn, db, message, values):
    conn.execute('INSERT INTO agent_reference_views VALUES (?,?)',
                 (message['id'], encrypt_secret(db, json.dumps(values, ensure_ascii=False))))
    attach_values(message, values)


def attach_values(message, values):
    if any(isinstance(item, dict) for item in values):
        values = [dict(kind='record', text=item) if isinstance(item, str) else item for item in values]
    # Earlier versions persisted a file answer as a generic encrypted reference.
    if (message.get('role') == 'assistant' and message.get('content','').startswith('According to')
            and 'the quoted bank data' in message['content'] and values and isinstance(values[0], dict)
            and any(item.get('kind')=='file' for item in values)):
        from .customer_quotes import display, MASK
        from ..qr_security import screen_payment_text
        values = [dict(kind='file-answer', text=MASK if screen_payment_text(v['text'])['flags'] else display(v['text']))
                  if v['kind']=='record' else v for v in values]
    if values and isinstance(values[0], dict):
        file_answers = [v['text'] for v in values if v['kind'] == 'file-answer']
        if file_answers:
            message['content'] = 'From your file — not written by NovaBank\n' + '\n'.join(file_answers)
            values = [v for v in values if v['kind'] != 'file-answer']
    if 'content' in message:
        message['content'] = message['content'].replace('the quoted bank data', '').replace(' ·  · ', ' · ')
    # Legacy ciphertext contains a string list. Its entries keep the record label.
    if values and isinstance(values[0], dict):
        message['bank_reference_items'] = values
        message['bank_references'] = [item['text'] for item in values]
    else:
        message['bank_references'] = values


def attach(db, owner, conversation, messages):
    with db.connect() as conn:
        views = dict(conn.execute("""
            SELECT v.message_id,v.ciphertext FROM agent_reference_views v
            JOIN messages m ON m.id=v.message_id JOIN conversations c ON c.id=m.conversation_id
            WHERE c.owner_id=? AND c.id=?""", (owner, conversation)))
    for message in messages:
        if message['id'] in views:
            attach_values(message, json.loads(decrypt_secret(db, views[message['id']])))
