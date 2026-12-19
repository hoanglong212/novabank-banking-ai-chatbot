"""Open bank-owned bill review without granting the model a payment tool."""
import re
import unicodedata

REVIEW = 'Review your unpaid bills below. Choose each bill and confirm it separately in the bank form. Never send your PIN in chat.'


def normalized(text):
    text = unicodedata.normalize('NFD', text.lower().replace('đ', 'd'))
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).strip(' .!,?').split())


def review_reply(conn, conversation_id, content):
    text = normalized(content)
    if re.fullmatch(r'(?:please )?(?:pay|settle) all (?:of )?(?:my |the |these )?(?:unpaid |outstanding )?bills(?: now)?'
                    r'|(?:tra|thanh toan) (?:het|tat ca)(?: cac)? hoa don(?: chua thanh toan)?', text):
        return REVIEW
    if not re.fullmatch(r'(?:(?:yes|ok|okay)[, ]+)?(?:pay (?:them all|all(?: of (?:them|these))?)|do it(?: for me)?|'
                        r'(?:tra|thanh toan) (?:het|tat ca))(?: now)?|yes|ok|okay|dong y', text):
        return None
    # A short reply can open review only in an immediately preceding bill context.
    rows = conn.execute('SELECT role,content FROM messages WHERE conversation_id=? ORDER BY created_at DESC,rowid DESC LIMIT 2',
                        (conversation_id,)).fetchall()
    if len(rows) != 2 or rows[0][0] != 'assistant' or rows[1][0] != 'user':
        return None
    previous = normalized(rows[0][1])
    if rows[0][1] == REVIEW or re.search(r'\b(?:unpaid bills?|pay (?:all|any) of these bills|hoa don chua thanh toan)\b', previous):
        return REVIEW
    return None
