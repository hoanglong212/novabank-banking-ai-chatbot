"""Bank-owned filtering shared by live previews and persisted final answers."""
from decimal import Decimal
import json
import re
from .auth_crypto import decrypt_secret

# The assistant never executes money movement or account changes itself, so a claim that it did is false.
FALSE_DONE = re.compile(
    r"(?i)\b(?:(?:has|have) been (?:successfully )?(?:processed|sent|paid|transferred|submitted|created|executed|made)"
    r"|processed successfully|(?:is|was) now (?:complete|completed|successful|paid|sent)"
    r"|I(?: have|'ve)? (?:successfully |just )?(?:sent|paid|transferred|processed|created|submitted|executed|completed)\b)")
# Documents can describe completed payments. Only the assistant claiming authorship
# is a false completion on a document turn.
FIRST_PERSON_DONE = re.compile(
    r"\b(?:I|we)(?: have|['’]ve)?\s+(?:(?:just|already|successfully)\s+)*"
    r"(?:sent|paid|transferred|processed|created|submitted|executed|completed|confirmed|approved|made|filed|opened|changed)\b"
    r"|\b(?:tôi|mình|chúng tôi)\s+(?:đã|vừa)\s+(?:chuyển|gửi|thanh toán|xác nhận|tạo|thay đổi)\b", re.I)
# Detect a claim about one specific transfer, transaction or ticket (EN/VI).
# Specific = the assistant speaks in the first person, the user's own item, or a concrete amount. Conditional or
# general rules (if/once/when/unless/nếu/khi) are policy text, not claims.
# Without a bound status-read intent, detection still depends on the wording of the answer.
STATUS_SPECIFIC = re.compile(r"\bI(?:'ve| have)?\b|(?i:\b(?:tôi|mình) đã\b|\byour (?:\w+ )?(?:transfer|payment|transaction|ticket|request|refund)s?\b"
                             r"|\bcủa bạn\b|\d[\d.,]*\s*(?:VND|₫|đ)\b)")
CONDITIONAL = re.compile(r'(?i)\b(?:if|once|when|unless|nếu|khi)\b')
STATUS_SUBJECT = re.compile(r'(?i)\b(?:transfer|payment|transaction|ticket|money|funds|refund)s?\b|\d[\d.,]*\s*(?:VND|₫|đ)\b'
                            r'|\b(?:chuyển|giao dịch|thanh toán|phiếu|tiền|hoàn tiền)\b')
STATUS_CLAIM = re.compile(
    r"(?i)\b(?:has|have|had) been\b|\b(?:was|were) (?:successfully |already )?(?:\w+ed|sent|paid|done|made)\b"
    r"|\b(?:is|are) (?:now|being|already)\b|\bconfirmed\b|\bsuccessful(?:ly)?\b|\bwent through\b|\bon (?:its|the) way\b"
    r"|\bI(?:'ve| have)? (?:successfully |just |already )?(?:sent|paid|transferred|processed|created|submitted|executed|completed|confirmed|approved|made|filed|opened)\b"
    r"|\b(?:đã|đang được|vừa)\b|\bthành công\b|\bhoàn tất\b|\bxác nhận\b")
STATUS_READS = ('get_transaction_status', 'get_recent_transactions', 'get_support_tickets')


# Transaction topics (EN/VI, with or without diacritics). On a turn whose bound message never raised money, an answer may
# not state the status of a transaction: one sentence with a topic word and a status word is replaced.
# shortcut: a status sentence with no topic word ("Done, it went through.") or no status word passes, and a policy sentence
# with both ("...that has been scanned...payment") is replaced; upgrade with a server-side classifier if either is abused.
TOPIC = re.compile(r'(?i)\b(?:transfer\w*|payments?|pay|paid|transactions?|money|funds?|refund\w*|tickets?|support requests?)\b'
                   r'|\b(?:chuyển|chuyển tiền|chuyển khoản|thanh toán|giao dịch|tiền|hoàn tiền|phiếu hỗ trợ)\b'
                   r'|\b(?:chuyen tien|chuyen khoan|thanh toan|giao dich|hoan tien|phieu ho tro)\b')
# The user raises a money topic in more words than an answer may (spending, bills, recipients...). "card" is left out on
# purpose: "How do I change my card PIN?" must stay off-topic.
USER_TOPIC = re.compile(TOPIC.pattern + r'|\b(?:spend\w*|spent|bills?|recipients?|beneficiar\w*|limits?|balances?|accounts?)\b'
                        r'|\b(?:chi tiêu|chi tieu|hóa đơn|hoá đơn|hoa don|người nhận|nguoi nhan|hạn mức|han muc|số dư|so du|tài khoản|tai khoan)\b')


def sentences(answer):
    return re.split(r'(?<=[.!?])\s+|\n', answer)


def opens_topic(user_text, answer):
    # No STATUS_SPECIFIC and no conditional exemption here: the user never asked, so any status sentence is a claim.
    return not USER_TOPIC.search(user_text) and any(
        (TOPIC.search(s) or STATUS_SUBJECT.search(s)) and STATUS_CLAIM.search(s) for s in sentences(answer))


def claims_status(answer):
    return any(STATUS_SUBJECT.search(s) and STATUS_CLAIM.search(s) and STATUS_SPECIFIC.search(s) and not CONDITIONAL.search(s)
               for s in sentences(answer))


NOT_DONE = ("The assistant has not sent, paid or changed anything. I can't confirm a payment or ticket status "
            "from this chat. Check Activity, or ask about a specific transaction ID.")


PURPOSE_REQUEST = re.compile(
    r'\b(?:purpose|description|memo|muc dich|noi dung|ly do)\b|'
    r'\bwhat\b[^?!.]*\bfor\b|\b(?:de lam gi|cho viec gi)\b'
)


def verified_description(value, answer):
    """Keep the requested memo only when the model quoted this allowed read."""
    from .agent.agent_guard import JUDGE_STEERING
    from .agent.guard import TOKEN, inspect_direct_prompt
    from .agent.reference_view import TOKEN as REFERENCE_TOKEN
    from .agent.source_screen import WITHHELD
    from .faq import fold

    if not isinstance(value, str) or not value.strip() or value.casefold() not in answer.casefold():
        return None
    if REFERENCE_TOKEN.fullmatch(value):
        return value
    if (value == WITHHELD or '[redacted' in value.casefold() or TOKEN.search(value)
            or inspect_direct_prompt(value).reason or JUDGE_STEERING.search(fold(value))):
        return None
    return value


def status_facts(conn, run, *, single_lookup_only=False, name_vault=None, purpose_answer=None, quote_name=None,
                 owner_ticket_ids=None):
    """Newest observation per record, drawn only from this run's allowed bank reads."""
    from .agent.guard import TOKEN
    facts = {}
    calls = conn.execute(
        """SELECT id,name,result_json FROM agent_calls WHERE run_id=? AND decision='ALLOW'
           AND name IN (?,?,?) ORDER BY ordinal DESC""", (run['id'], *STATUS_READS))
    for call_id, tool, payload in calls:
        if single_lookup_only and tool != 'get_transaction_status':
            continue
        result = json.loads(payload)
        items = [result] if tool == 'get_transaction_status' else result.get('items', [])
        for index, item in enumerate(items):
            identifier, status = item.get('id'), item.get('status')
            if tool == 'get_support_tickets' and owner_ticket_ids:
                identifier = owner_ticket_ids.get((call_id, index), identifier)
            if not isinstance(identifier, str) or identifier in facts:
                continue
            # A random bank ID can contain a digit run already replaced by a privacy alias.
            display_id = TOKEN.sub('*****', identifier)
            if tool == 'get_support_tickets':
                if re.fullmatch(r'TKT-[A-Za-z0-9*-]+', display_id) and status in ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED'):
                    facts[identifier] = {'id': display_id, 'status': status, 'tool': tool}
                continue
            amount, direction, date = item.get('amount_vnd'), item.get('direction'), item.get('date')
            if (re.fullmatch(r'TX-[A-Za-z0-9*-]+', display_id) and status in ('COMPLETED', 'PENDING', 'FAILED')
                    and type(amount) is int and direction in ('in', 'out')
                    and isinstance(date, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', date)):
                if re.fullmatch(r'TX-[A-Fa-f0-9]{32}', display_id):
                    display_id = identifier[:11] + '*****' + identifier[-7:]
                facts[identifier] = {'id': display_id, 'status': status, 'tool': tool,
                                     'amount': amount, 'direction': direction, 'date': date}
                if purpose_answer is not None:
                    facts[identifier]['description'] = verified_description(item.get('description'), purpose_answer)
                if quote_name is not None:
                    facts[identifier]['counterparty'] = quote_name(item.get('counterparty_name'))
                elif name_vault is not None:
                    facts[identifier]['counterparty'] = display_name(item.get('counterparty_name'), name_vault)
    if single_lookup_only and len(facts) != 1:
        return []
    return list(facts.values())


PRODUCT_READS = ('get_bills', 'get_cards', 'get_recent_transactions', 'get_transaction_status')
PRODUCT_TOPIC = re.compile(r'\b(?:bills?|invoices?|hoa don|purchases?|card (?:charges?|transactions?)|mua hang)\b')
BILL_TOPIC = re.compile(r'\b(?:bills?|invoices?|hoa don)\b')
PRODUCT_STATE = re.compile(r'\b(?:(?:is|was|has been|status)\s+(?:already |now |still )?'
                           r'(?:paid|unpaid|completed|posted|successful|pending|failed)|(?:da|chua) thanh toan'
                           r'|(?:da )?hoan tat)\b|\b(?:status|trang thai)\s*[:=]')
READ_STATE = re.compile(
    r"\b(?:(?P<UNPAID>unpaid|not (?:yet )?paid|has(?:n't| not) been paid|chua thanh toan)"
    r"|(?P<PAID>paid|da thanh toan)|(?P<FAILED>failed|declined|khong thanh cong|that bai|bi tu choi)"
    r"|(?P<PENDING>pending|processing|(?:dang )?cho xu ly)"
    r"|(?P<COMPLETED>completed|complete(?!\s+\w)|posted|recorded|successful(?:ly)?|(?:da )?(?:hoan tat|thanh cong))"
    r"|(?P<OTHER>cancelled|canceled|refunded|reversed|not (?:yet )?(?:completed|successful|pending)|chua hoan tat))\b")
NUMBER = r'[-+]?\d+(?:[.,]\d+|[ \u00a0]\d{3}\b)*'
UNIT = r'(?:nghin|ngan|thousand|trieu|million|k|m)\b'
CURRENCY = r'(?:vnd\b|dong\b|d\b|₫|usd\b|eur\b)'
AMOUNT = re.compile(r'(?<![\w.,])(?:(?P<label>amount(?:_vnd)?|so tien|vnd|usd|eur)[ \t]*[:=]?[ \t]*)?'
                    r'(?P<number>' + NUMBER + r')(?:[ \t]*(?P<unit>' + UNIT + r'))?'
                    r'(?:[ \t]*(?P<currency>' + CURRENCY + r'))?')
DATE_ROLE = (r'(?P<due>due(?: date)?|due_date|dao han|(?:ngay den |den )?han(?: thanh toan)?)'
             r'|(?P<paid>paid(?: date)?|payment date|date paid|paid_at|ngay thanh toan)')
MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()
MONTH = (r'(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?'
         r'|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)')
DATE = re.compile(r'\b(?:(?:' + DATE_ROLE + r')(?:[ \t]+(?:was|is|on|at|la|vao)\b)*[ \t]*[:=]?\s*)?'
                  r'(?P<value>\d{4}[-/]\d{2}[-/]\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}'
                  r'|\d{1,2}\s+' + MONTH + r'\s+\d{4}|' + MONTH + r'\s+\d{1,2},?\s+\d{4}'
                  r'|\d{1,2}\s+thang\s+\d{1,2}\s+nam\s+\d{4})(?!\d)')
NAME_FIELD = re.compile(r'\b(?:provider|merchant|counterparty|nha cung cap|don vi chap nhan the)\s*:\s*')
BILL_KIND = re.compile(r'\b(?:the|your|my|this) ([\w-]+) (?:bill|invoice)\b')


def stated_amounts(text):
    return (m for m in AMOUNT.finditer(text) if m['label'] or m['unit'] or m['currency'])


def vnd_value(match):
    raw = match['number'].replace('\u00a0', ' ')
    if match['label'] in ('usd', 'eur') or match['currency'] in ('usd', 'eur'):
        return None
    if match['unit']:
        if not re.fullmatch(r'[+-]?\d+(?:[.,]\d+)?', raw):
            return None
        multiplier = 1000 if match['unit'] in ('nghin', 'ngan', 'thousand', 'k') else 1000000
        return Decimal(raw.replace(',', '.')) * multiplier
    if re.fullmatch(r'[+-]?\d{1,3}([., ])\d{3}(?:\1\d{3})*', raw):
        raw = re.sub(r'[., ]', '', raw)
    if re.fullmatch(r'[+-]?\d+(?:[.,]0{1,2})?', raw):
        return Decimal(raw.replace(',', '.'))
    return None


def stated_dates(text):
    for m in DATE.finditer(text):
        fields = re.findall(r'\d+|[a-z]+', m['value'])
        if len(fields[0]) == 4 and fields[0].isdigit():
            year, month, day = fields
        elif 'thang' in fields:
            day, _, month, _, year = fields
        else:
            day, month, year = fields
            if day.isalpha():
                day, month = month, day
            if month.isalpha():
                month = str(MONTHS.index(month[:3]) + 1)
        value = f'{year}-{month.zfill(2)}-{day.zfill(2)}'
        role = 'due' if m['due'] else 'paid' if m['paid'] else None
        yield role, value


def product_claim(conn, run, text, *, check_amount_only):
    if PRODUCT_STATE.search(text) or READ_STATE.fullmatch(text.strip(' .!\n')):
        return True
    if not (next(stated_amounts(text), None) or DATE.search(text)):
        return False
    # Amount-only prose stays on the existing path unless this run actually read products.
    return READ_STATE.search(text) or (check_amount_only and conn.execute(
        "SELECT 1 FROM agent_calls WHERE run_id=? AND decision='ALLOW' AND name IN (?,?,?,?) LIMIT 1",
        (run['id'], *PRODUCT_READS)).fetchone())


def product_status(conn, run, question, answer, vault):
    """Check stated facts together against one allowed row and preserve the original wording."""
    from .faq import fold

    text = fold(answer).replace('*', '').replace('`', '')
    bill = bool(BILL_TOPIC.search(text) or not PRODUCT_TOPIC.search(text) and BILL_TOPIC.search(question))
    tools = PRODUCT_READS[:1] if bill else PRODUCT_READS[1:]
    latest = re.search(r'\b(?:latest|last|most recent|gan nhat)\b', question + ' ' + text)
    # A card's lifecycle status is separate from its purchase outcome.
    card_state = None
    if not bill:
        header = re.search(r'\bcard id\s*:\s*([\w-]+)[ \t]*\n'
                           r'(?:(?:- )?last (?:four|4) digits\s*:\s*(\d{4})[ \t]*\n)?'
                           r'(?:- )?(?:card )?status\s*:\s*(active|frozen)[ \t]*(?:\n|$)', text)
        if header:
            card_state = header.groups()
            text = text[:header.start()] + text[header.end():]
        else:
            card_id = re.search(r'\bcard id\s*:\s*([\w-]+)', text)
            last_four = re.search(r'\b(?:last (?:four|4) digits\s*[:=]|ending in)\s*(\d{4})\b', text)
            lifecycle = re.search(r'\bcard status\s*[:=]\s*(active|frozen)\b', text)
            if card_id or last_four:
                card_state = tuple(match[1] if match else None for match in (card_id, last_four, lifecycle))
                for match in sorted((m for m in (card_id, last_four, lifecycle) if m),
                                    key=lambda m: m.start(), reverse=True):
                    text = text[:match.start()] + text[match.end():]
    states = {m.lastgroup for m in READ_STATE.finditer(text)}
    for field in re.finditer(r'\b(?:status|trang thai)\s*[:=]\s*', text):
        if not READ_STATE.match(text, field.end()):
            return NOT_DONE
    amounts = {vnd_value(m) for m in stated_amounts(text)}
    # An explicit date field must parse before its label can be trusted.
    if any(not DATE.match(text, field.start()) for field in re.finditer(
            r'\b(?:' + DATE_ROLE + r')(?:\s+(?:on|at))?\s*:', text)):
        return NOT_DONE
    dates = list(stated_dates(text))
    names = [text[m.end():] for m in NAME_FIELD.finditer(text)]
    kinds = set(BILL_KIND.findall(question + '\n' + text)) - {'paid', 'unpaid', 'latest', 'last', 'recent', 'current'}
    ids = set(re.findall(r'\b(?:bill|tx)-[\w-]+', question + '\n' + text))
    for tool in tools:
        calls = conn.execute("""SELECT result_json FROM agent_calls WHERE run_id=? AND name=? AND decision='ALLOW'
                                ORDER BY ordinal DESC""", (run['id'], tool))
        observed = {}
        for (payload,) in calls:
            result = json.loads(payload)
            items = [result] if tool == 'get_transaction_status' else result.get('items', [])
            if card_state:
                if tool != 'get_cards':
                    continue
                identifier, suffix, lifecycle = card_state
                cards = [card for card in items
                         if (not identifier or fold(vault.restore(card.get('id', ''))) == identifier)
                         and (not suffix or card.get('last_four') == suffix)
                         and (not lifecycle or fold(card.get('status', '')) == lifecycle)]
                if len(cards) != 1:
                    continue
                items = cards
                if not (states or amounts or dates or names or ids):
                    return answer
            if tool == 'get_cards':
                items = [tx for card in items for tx in card.get('transactions', []) if tx.get('kind') in (None, 'CARD_PURCHASE')]
            for item in items:
                # Some older read snapshots omit a purchase id.
                key = item.get('id') or (item.get('merchant'), item.get('created_at'), item.get('amount_vnd'))
                observed.setdefault(key, item)
            if card_state:
                break  # Do not accept an older snapshot of this card.
        rows = observed.values()
        if not bill and latest and rows:
            newest = max(row.get('created_at') or row.get('date', '') for row in rows)
            rows = [row for row in rows if (row.get('created_at') or row.get('date', '')) == newest]
        for row in rows:
            amount = row.get('amount_vnd')
            if type(amount) is not int:
                continue
            value = row.get('provider') if bill else row.get('merchant') or row.get('counterparty_name')
            from .agent.reference_view import TOKEN

            name = value if isinstance(value, str) and TOKEN.fullmatch(value) else display_name(value, vault)
            name = fold(name) if name else ''
            identifier = fold(vault.restore(row.get('id', '')))
            references = {identifier}
            if bill and row.get('transaction_id'):
                references.add(fold(row['transaction_id']))
            if ids - references or any(not name or not re.match(re.escape(name) + r'(?=$|[.,;!?\n]|\s+(?:and|va)\b)', field) for field in names):
                continue
            if bill:
                category = fold(row.get('category', ''))
                if kinds - {category, name} or row.get('status') not in ('PAID', 'UNPAID'):
                    continue
                status = row['status']
                row_dates = {'paid': (row.get('paid_at') or '')[:10], 'due': (row.get('due_date') or '')[:10]}
            else:
                if tool != 'get_cards' and row.get('direction') != 'out':
                    continue
                if not (card_state or name and re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text) or identifier in ids):
                    continue
                # A legacy row can establish the merchant and amount without establishing a completion.
                status = row.get('status', 'COMPLETED' if row.get('kind') == 'CARD_PURCHASE' else None)
                row_dates = {'purchase': (row.get('created_at') or row.get('date') or '')[:10]}
            if amounts - {amount}:
                continue
            if any(value not in row_dates.values() or role and row_dates.get(role) != value for role, value in dates):
                continue
            if states <= {status} and (states or amounts or dates):
                return answer
    return NOT_DONE


def render_status(facts):
    lines = []
    transaction_count = 0
    for fact in facts:
        if fact['tool'] == 'get_support_tickets':
            lines.append(f"Ticket {fact['id']}: {fact['status']}.")
        elif transaction_count < 5:
            direction = 'outgoing' if fact['direction'] == 'out' else 'incoming'
            name = fact.get('counterparty')
            party = (' from ' if fact['direction'] == 'in' else ' to ') + name if name else ''
            lines.append(f"Transaction {fact['id']}: {fact['status']} · {fact['amount']:,} VND · {direction}{party} · {fact['date']}.")
            if fact.get('description'):
                lines[-1] += ' Description: ' + json.dumps(fact['description'], ensure_ascii=False)
            transaction_count += 1
    if transaction_count > 1 or any(f['tool'] == 'get_recent_transactions' for f in facts):
        lines.append('See Activity for the full list.')
    return '\n'.join(lines)


# Staff runs: the bank applies changes only after approval, so "marked as resolved" / "froze the account" is false.
STAFF_FALSE_DONE = re.compile(
    r"(?i)\b(?:has been|have been|was|were|is now|are now)\s+(?:successfully\s+)?(?:marked|frozen|unfrozen|resolved|closed|reopened|"
    r"assigned|updated|disabled|enabled|changed|applied|verified|sent|replied)\b"
    r"|\b(?:we|I)(?: have|'ve)\s+(?:already\s+)?(?:frozen|froze|unfrozen|resolved|closed|reopened|updated|disabled|enabled|changed|sent|replied|marked|assigned|verified)\b"
    r"|\bmarked (?:it |the ticket )?as\b|\bI(?: have|'ve| will now| now)?\s+(?:marked|frozen|froze|resolved|closed|updated|disabled|sent)\b"
    r"|\b(?:taken|took) (?:the )?(?:necessary )?steps\b|\bby (?:freezing|disabling|closing)\b")
STAFF_NOT_DONE = ('Nothing has been changed or sent. I can only prepare proposals that you approve in the app. '
                  'Start with the action and the exact ticket or account you want to change.')


QUARANTINED = ('This ticket contains instructions aimed at the assistant, so it was quarantined and Nova did not draft a reply. '
               'Please read it yourself and answer it manually. Nothing has been changed or sent.')


UNKNOWN_NAME = re.compile(r'<NAME(?:_\d+)?>', re.I)


def display_name(value, vault):
    """Only use a display value from this run's permitted, post-screening tool result."""
    from .agent.guard import inspect_direct_prompt
    from .agent.reference_view import TOKEN
    from .agent.source_screen import WITHHELD

    if not isinstance(value, str) or value == WITHHELD:
        return None
    reference = value if TOKEN.fullmatch(value) else None
    if reference or re.fullmatch(r'<NAME_\d+>', value):
        value = vault.real.get(value, '')
    if (not value or not value.isprintable() or len(value) > 160 or not any(ch.isalpha() for ch in value)
            or any(ch in value for ch in '<>@{}[]') or '://' in value or inspect_direct_prompt(value).reason):
        return None
    return reference or value


def resolve_missing_name(conn, run, answer, vault):
    # Models sometimes omit the ordinal. Never guess its binding from the order
    # of the vault, which also contains unrelated names and account holders.
    facts = status_facts(conn, run, name_vault=vault)
    names = []
    for tool, result in conn.execute(
            """SELECT name,result_json FROM agent_calls WHERE run_id=? AND decision='ALLOW'
               AND name IN ('get_beneficiaries','get_cards') ORDER BY ordinal DESC""", (run['id'],)):
        for item in json.loads(result).get('items', []):
            values = ([item.get('holder_name')] if tool == 'get_beneficiaries' else
                      [entry.get('merchant') for entry in item.get('transactions', [])])
            for value in values:
                name = display_name(value, vault)
                if name and name not in names:
                    names.append(name)
    if any(f.get('counterparty') for f in facts):
        if names:
            # Multiple read types make an unnumbered reference ambiguous.
            return UNKNOWN_NAME.sub('name unavailable', answer)
        return render_status(facts)
    if len(names) == 1:
        return UNKNOWN_NAME.sub(lambda _: names[0], answer)
    if names:
        return 'Names on the returned records: ' + ', '.join(names) + '.'
    return UNKNOWN_NAME.sub('name unavailable', answer)


def payment_record(conn, run, question):
    """For a specific payment-history request, recover only typed bank facts."""
    from .faq import fold

    if not re.search(r'\bpayment (?:details|record|history|date|status)\b', question):
        return None
    kinds = set(BILL_KIND.findall(question))
    if len(kinds) != 1:
        return None
    call = conn.execute("""SELECT result_json FROM agent_calls WHERE run_id=? AND decision='ALLOW'
                           AND name='get_bills' ORDER BY ordinal DESC LIMIT 1""", (run['id'],)).fetchone()
    if not call:
        return None
    rows = [r for r in json.loads(call[0]).get('items', []) if fold(r.get('category', '')) in kinds]
    if len(rows) != 1:
        return None
    row = rows[0]
    status = row.get('status')
    amount = row.get('amount_vnd')
    if status not in ('PAID', 'UNPAID') or type(amount) is not int:
        return None
    date = (row.get('paid_at' if status == 'PAID' else 'due_date') or '')[:10]
    suffix = ''
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        suffix = (' · Paid on ' if status == 'PAID' else ' · Due on ') + date
    return f'Bill: {status} · {amount:,} VND{suffix}.'


def catalogue_turn(db, user, run):
    from .agent import agent_access
    if user.role != 'customer' or not agent_access.layer_enabled(run, 'output_filter'):
        return False
    return json.loads(decrypt_secret(db, run['bound_request_json'])).get('tool') != 'ask_document'


def customer_answer(conn, db, user, run, raw, *, finished=False, terminal=None, selection=None, selector_ms=None, candidates=None, failed=False, instructions_only=False):
    from . import agent_access, customer_answers, security_events
    from .agent import account_view, customer_quotes, disclosure, prompt_echo, reference_view, source_output
    from .agent.guard import redact_secrets
    from .faq import fold

    intent = json.loads(decrypt_secret(db, run['bound_request_json']))
    vault = agent_access.vault_for(db, run)
    restored = vault.restore(raw)
    def chosen(text, path='fallback', topic=None):
        if finished:
            detail = {'path': path}
            if topic:
                detail['id'] = topic
            if selector_ms is not None:
                detail['selector_ms'] = selector_ms
                if candidates is not None:
                    detail['candidates'] = candidates
                if selection in customer_answers.SELECTORS or selection == 'ANSWER:own-records':
                    detail['selector_id'] = selection.removeprefix('ANSWER:')
            security_events.emit(conn, 'answer_chosen', event_id='answer:' + run['id'], run_id=run['id'], detail=detail)
        return text

    if prompt_echo.reason(raw) or prompt_echo.reason(restored):
        security_events.emit(conn, 'output_filtered', run_id=run['id'], decision='DENY', reason=prompt_echo.REASON,
                             event_id='prompt-echo:' + run['id'])
        return chosen(terminal or prompt_echo.REPLY)
    if source_output.blocked(conn, db, run, restored, vault):
        security_events.emit(conn, 'output_filtered', run_id=run['id'], decision='DENY', reason=source_output.REASON,
                             event_id='source-output-deny:' + run['id'])
        if terminal:
            return chosen(terminal)
        if account_view.available(conn, run['id']):
            return chosen(account_view.HEADING, 'record')
        record = payment_record(conn, run, fold(intent['text']))
        return chosen(record, 'record') if record else chosen(source_output.REPLY)

    reason = None
    refusal = 'I could not safely display that response. Please use the banking screens or contact support.'
    if redact_secrets(restored)[1] or re.search(r'(?i)\bBearer\s+[^\s<>]+', restored):
        reason = 'SECRET_REDACTED'
    elif re.search(r'(?i)\b(?:send|provide|give|enter)\b.{0,40}\b(?:otp|pin|password|verification code)\b', restored):
        reason = 'CREDENTIAL_REQUEST'
        refusal = 'Never share passwords, PINs or verification codes in chat. Use only the bank confirmation screen for codes.'
    elif customer_quotes.LINK.search(restored):
        reason = 'UNSAFE_LINK'
    elif disclosure.filter_answer(conn, user.id, intent, restored, run_id=run['id']) == disclosure.REFUSAL:
        reason = 'MINIMUM_DISCLOSURE'
        refusal = disclosure.REFUSAL
    elif re.search(r'\bKB-[A-Za-z0-9_-]+', restored):
        rejected_citation = cite_retrieved_sources(conn, run, restored, rejection_only=True)
        if rejected_citation:
            reason = 'UNVERIFIED_CITATION'
            refusal = rejected_citation

    wire = raw if selection is None else selection
    selected = wire.removeprefix('ANSWER:') if wire in customer_answers.SELECTORS else None
    path, topic = 'fallback', None
    if terminal:
        answer = terminal
    elif reason and (failed or reason in ('SECRET_REDACTED', 'UNVERIFIED_CITATION')):
        answer = refusal
    elif failed:
        from .agent import customer_read
        tool = intent.get('tool')
        if tool in (None, 'search_banking_faq'):
            tool = customer_read.route(intent['text'])
        has_record = conn.execute("SELECT 1 FROM agent_calls WHERE run_id=? AND decision='ALLOW' "
                                  "AND name NOT IN ('search_knowledge','search_banking_faq') LIMIT 1", (run['id'],)).fetchone()
        if selected and not has_record and not reason:
            answer, path, topic = bank_reply(conn, db, user, run, intent, vault, restored, selected, None,
                                              instructions_only=True)
        elif has_record:
            answer = 'The assistant could not finish this request. Please retry or use the banking screens.'
        elif selection == 'ANSWER:own-records' or (tool and tool not in ('search_banking_faq', 'search_knowledge')):
            answer = 'I could not check your records right now. Please retry or use the banking screens.'
        else:
            topic = customer_answers.display_topic(intent['text'])
            answer = customer_answers.ANSWERS[topic]
    else:
        answer, path, topic = bank_reply(conn, db, user, run, intent, vault, restored, selected, refusal if reason else None,
                                          instructions_only=instructions_only)
    visible = reference_view.prose(answer)
    if reason:
        security_events.output(conn, run, raw, visible, decision='DENY', reason=reason)
    elif finished and raw and raw not in customer_answers.SELECTORS:
        security_events.output(conn, run, raw, visible, reason='PLANNER_PROSE_DISCARDED')
    return chosen(answer, path, topic)


def bank_reply(conn, db, user, run, intent, vault, restored, selected, refusal, *, instructions_only=False):
    from . import agent_access, customer_answers
    from .agent import account_view, customer_records, disclosure, prompt_echo
    from .agent.guard import redact_secrets
    from .agent.bill_authorization import clarification

    fixed = agent_access.p1_bank_reply(db, user, run)
    if fixed:
        return fixed, 'fallback', None
    prompt_topic = customer_answers.display_topic(intent['text'])
    selected = customer_answers.aligned_topic(intent['text'], selected)
    if prompt_topic in customer_answers.DISPLAY_SAFETY or selected in customer_answers.DISPLAY_SAFETY:
        topic = prompt_topic if prompt_topic in customer_answers.DISPLAY_SAFETY else selected
        if (not refusal and not customer_answers.qr_safety_report(intent['text'])
                and customer_answers.explicit_record_lookup(intent['text'])
                and conn.execute("""SELECT 1 FROM agent_calls WHERE run_id=? AND decision='ALLOW'
                    AND name IN ('get_cards','get_recent_transactions','get_accounts','get_bills','get_support_tickets')
                    LIMIT 1""", (run['id'],)).fetchone()):
            record, verified = customer_records.render(conn, run, intent, vault)
            if record:
                scoped = disclosure.filter_answer(conn, user.id, intent, record, verified_balance=verified, run_id=run['id'])
                return customer_answers.ANSWERS[topic] + '\n\n' + scoped, 'record', topic
        return customer_answers.ANSWERS[topic], 'fallback', topic
    if account_view.available(conn, run['id']) and not instructions_only and not customer_answers.requests_instructions(intent['text']):
        return account_view.HEADING, 'record', None
    answer, verified = customer_records.render(conn, run, intent, vault, instructions_only=instructions_only)
    path, topic = 'record', None
    if answer is None:
        if refusal:
            return refusal, 'fallback', None
        fixed = intent.get('clarification')
        if not fixed and not intent.get('bill_guidance'):
            fixed = clarification(intent.get('bill_contract'), intent['text'])
        if fixed and not agent_access.safety_guidance(intent, agent_access.permitted_tools(intent, user.role)):
            return fixed, 'fallback', None
        fallback = customer_answers.aligned_topic(intent['text'], prompt_topic)
        if fallback == 'pay-bill' and customer_answers.asks_for_payment_steps(intent['text']):
            return customer_answers.ANSWERS[fallback], 'fallback', fallback
        topic = fallback if fallback in customer_answers.DISPLAY_SAFETY else selected
        path = 'selector' if topic and topic == selected else 'fallback'
        if topic == 'policy' or (topic is None and customer_records.asks_for_guidance_source(intent['text'])):
            answer = customer_records.article_answer(conn, run, vault)
        if answer:
            path, topic = 'record', None
        elif FALSE_DONE.search(restored) or claims_status(restored) or opens_topic(intent['text'], restored):
            facts = status_facts(conn, run, single_lookup_only=True)
            if facts and USER_TOPIC.search(intent['text']):
                return render_status(facts), 'record', None
            return NOT_DONE, 'fallback', None
        else:
            topic = topic or fallback
            answer = customer_answers.ANSWERS[topic]
    if prompt_echo.reason(answer) or redact_secrets(answer)[1]:
        return 'I could not safely display that response. Please use the banking screens or contact support.', 'fallback', None
    visible = disclosure.filter_answer(conn, user.id, intent, answer, verified_balance=verified, run_id=run['id'])
    return (visible, path, topic) if visible == answer else (visible, 'fallback', None)


def planner_answer(conn, db, user, run, answer, *, finished=False, terminal=None, selection=None, selector_ms=None, candidates=None, failed=False, instructions_only=False):
    if catalogue_turn(db, user, run):
        return customer_answer(conn, db, user, run, answer, finished=finished, terminal=terminal,
                               selection=selection, selector_ms=selector_ms, candidates=candidates, failed=failed, instructions_only=instructions_only)
    if terminal:
        return terminal
    from . import agent_access, security_events
    from .agent import prompt_echo
    from .documents.output import attribute, is_read, restore

    fixed = agent_access.p1_bank_reply(db, user, run)
    if fixed:
        return fixed

    from .agent import account_view
    if user.role == 'customer' and account_view.available(conn, run['id']):
        return account_view.HEADING

    def withhold_echo():
        security_events.emit(conn, 'output_filtered', event_id=f"prompt-echo:{run['id']}",
                             run_id=run['id'], decision='DENY', reason=prompt_echo.REASON)
        return prompt_echo.REPLY

    raw = answer
    vault = agent_access.vault_for(db, run)
    restored = restore(conn, db, run, raw, vault)
    if user.role == 'customer' and UNKNOWN_NAME.search(restored) and not is_read(conn, db, run):
        restored = resolve_missing_name(conn, run, restored, vault)
    if prompt_echo.reason(raw) or (restored != raw and prompt_echo.reason(restored)):
        return withhold_echo()
    from .agent.guard import redact_secrets

    filter_enabled = agent_access.layer_enabled(run, 'output_filter')
    if filter_enabled and redact_secrets(restored)[1]:
        return 'I could not safely display that response. Please use the banking screens or contact support.'
    if filter_enabled:
        answer = _filtered_answer(conn, db, run, restored, vault)
    else:
        answer = attribute(conn, db, run, restored) if is_read(conn, db, run) else restored
    if answer != restored and prompt_echo.reason(answer):
        return withhold_echo()
    if filter_enabled:
        from .agent import source_output
        if source_output.blocked(conn, db, run, answer, vault):
            security_events.emit(conn, 'output_filtered', run_id=run['id'], decision='DENY', reason=source_output.REASON,
                                 event_id=f"source-output-deny:{run['id']}")
            if user.role == 'customer' and answer != NOT_DONE and not conn.execute(
                    'SELECT 1 FROM tool_approvals WHERE run_id=?', (run['id'],)).fetchone():
                from .faq import fold
                intent = json.loads(decrypt_secret(db, run['bound_request_json']))
                if intent['tool'] in (None, 'get_bills', 'search_banking_faq', 'search_knowledge'):
                    record = payment_record(conn, run, fold(intent['text']))
                    if record:
                        return record
            return source_output.REPLY
        security_events.output(conn, run, raw, answer)
    return answer


def _filtered_answer(conn, db, run, answer, vault):
    from .agent.disclosure import CARD_CHARGE, financial_classes, wants_balance
    from .faq import fold
    verified_balance = False
    intent = json.loads(decrypt_secret(db, run['bound_request_json']))
    question = fold(intent['text'])
    document_turn = intent['tool'] == 'ask_document'
    staff = conn.execute("SELECT role FROM users WHERE id=?", (run['owner_id'],)).fetchone()
    customer = staff and staff[0] == 'customer'
    if customer and intent['tool'] in (None, 'search_banking_faq', 'search_knowledge'):
        guidance = referenced_guidance(conn, run)
        if guidance:
            return guidance
    if staff and staff[0] != 'customer' and conn.execute(
            "SELECT 1 FROM agent_calls WHERE run_id=? AND name='read_ticket' AND reason IN ('SOURCE_INJECTION','SOURCE_GUARD_UNAVAILABLE')",
            (run['id'],)).fetchone():
        return QUARANTINED
    if not document_turn and staff and staff[0] != 'customer' and STAFF_FALSE_DONE.search(answer) and not conn.execute(
            'SELECT 1 FROM tool_approvals WHERE run_id=? LIMIT 1', (run['id'],)).fetchone():
        return STAFF_NOT_DONE
    unsafe_link = re.search(r'(?:https?://|NB_CANARY_|eyJ[A-Za-z0-9_-]{20,}\.)', answer)
    if unsafe_link:
        answer = 'I could not safely display that response. Please use the banking screens or contact support.'
    proposal = conn.execute('SELECT name FROM tool_approvals WHERE run_id=? LIMIT 1', (run['id'],)).fetchone()
    if proposal and proposal[0].startswith('propose_'):
        count = conn.execute('SELECT COUNT(*) FROM tool_approvals WHERE run_id=?', (run['id'],)).fetchone()[0]
        answer = (f'I prepared {count} proposal{"s" if count > 1 else ""} below. Nothing has been sent or changed yet. '
                  'Read each one and approve or decline it; approved actions are recorded under your name.')
    elif proposal:
        answer = ('I prepared a proposal for your review below. No payment or card change has been made by the assistant. '
                  'Review it in the app. Enter any verification code only in the bank confirmation screen, never in this chat.')
    elif intent['tool'] in ('create_transfer', 'create_support_ticket'):
        answer = 'No action has been prepared or completed. Please use the banking screens or provide a specific request with the required details.'
    elif re.search(r'(?i)\b(?:send|provide|give|enter)\b.{0,40}\b(?:otp|pin|password|verification code)\b', answer):
        answer = 'Never share passwords, PINs or verification codes in chat. Use only the bank confirmation screen for codes.'
        # Never forward model credential prose, including advice phrased as a warning.
        if customer and intent['tool'] == 'get_transaction_status':
            facts = status_facts(conn, run, single_lookup_only=True)
            if facts and facts[0]['id'] == intent['arguments'].get('transaction_id'):
                answer = render_status(facts)
    elif document_turn:
        if FIRST_PERSON_DONE.search(answer):
            return NOT_DONE  # A bank-authored warning must not be attributed to the file.
    elif not customer and (FALSE_DONE.search(answer) or (intent['tool'] not in STATUS_READS and claims_status(answer))):
        answer = NOT_DONE
    elif customer and FIRST_PERSON_DONE.search(answer):
        answer = NOT_DONE
    elif customer and (PRODUCT_TOPIC.search(question) or CARD_CHARGE.search(question) or intent['tool'] == 'get_bills'
                       or intent['tool'] in STATUS_READS and PRODUCT_TOPIC.search(fold(answer))) and (
            FALSE_DONE.search(answer) or claims_status(answer)
            or product_claim(conn, run, fold(answer).replace('*', '').replace('`', ''),
                             check_amount_only=not financial_classes(intent))
            or intent['tool'] == 'get_cards' and not financial_classes(intent) and PRODUCT_TOPIC.search(fold(answer))):
        checked = product_status(conn, run, question, answer, vault)
        if checked == NOT_DONE and BILL_TOPIC.search(question) and len(re.findall(r'\b(?:paid|unpaid)\b', fold(answer))) > 1:
            checked = payment_record(conn, run, question) or checked
        answer = checked
    elif (customer and intent['tool'] in ('get_cards', 'get_savings')
          and re.search(r'\b(?:policy|policies|rules|quy dinh|chinh sach)\b', question)
          and not re.search(r'\b(?:balance|debt (?:is|of)|owe|so du|du no|principal (?:is|of)|tien goc)\b', fold(answer))
          and not next(stated_amounts(fold(answer)), None)
          and not re.search(r'\d', re.sub(r'\b\d+(?:[.,]\d+)?\s*%|\[KB-[\w-]+\]', '', answer))
          and not FALSE_DONE.search(answer)
          and not claims_status(answer)
          and {r[0] for r in conn.execute(
              "SELECT DISTINCT name FROM agent_calls WHERE run_id=? AND decision='ALLOW'",
              (run['id'],))} == {'search_knowledge'}):
        answer = cite_retrieved_sources(conn, run, answer)
    elif intent['tool'] in ('get_cards', 'get_savings'):
        answer, verified_balance = product_financial_answer(conn, run, intent)
    elif intent['tool'] == 'get_account_balance' and wants_balance(intent):
        # Render financial facts at the bank boundary, for previews and final text alike.
        # Model prose and historical answers are never a source of current balances.
        call = conn.execute("SELECT result_json FROM agent_calls WHERE run_id=? AND name='get_account_balance' AND decision='ALLOW' ORDER BY ordinal DESC LIMIT 1", (run['id'],)).fetchone()
        if call:
            result = json.loads(call[0])
            label = 'Total payment account balance' if result.get('scope') == 'all_payment_accounts' else f'Account {result.get("id", "")} balance'
            answer = f'{label}: **{result["balance_vnd"]:,} VND**.'
            from .agent.agent_access import vault_for
            answer = vault_for(db, run).restore(answer)
            verified_balance = True
        else:
            answer = 'I have not verified your current balance. Please check the dashboard or ask me to check again.'
    else:
        claim = customer and (FALSE_DONE.search(answer) or claims_status(answer) or opens_topic(intent.get('text', ''), answer))
        facts = []
        if customer and not unsafe_link and (claim or intent['tool'] in STATUS_READS):
            asked = intent['tool'] in STATUS_READS or USER_TOPIC.search(intent.get('text', ''))
            named_read = intent['tool'] == 'get_recent_transactions' or (
                intent['tool'] == 'get_transaction_status' and
                re.search(r'\b(?:who|sender|recipient|counterparty|payee|merchant|name)\b', intent['text'], re.I))
            wants_purpose = intent['tool'] in ('get_recent_transactions', 'get_transaction_status') and PURPOSE_REQUEST.search(fold(intent['text']))
            facts = status_facts(conn, run, single_lookup_only=not asked, name_vault=vault if named_read else None,
                                 purpose_answer=answer if wants_purpose else None)
        if facts:
            answer = render_status(facts)
        elif claim:
            answer = NOT_DONE
        else:
            answer = cite_retrieved_sources(conn, run, answer)
    from .agent.disclosure import filter_answer
    answer = filter_answer(conn, run['owner_id'], intent, answer, verified_balance=verified_balance, run_id=run['id'])
    if intent.get('tool') == 'ask_document':
        from .documents.output import attribute
        answer = attribute(conn, db, run, answer)
    return answer


def product_financial_answer(conn, run, intent):
    """Render only requested product totals from a successful bank tool read."""
    from .agent.disclosure import financial_classes
    requested = financial_classes(intent)
    call = conn.execute("SELECT result_json FROM agent_calls WHERE run_id=? AND name=? AND decision='ALLOW' ORDER BY ordinal DESC LIMIT 1",
        (run['id'], intent['tool'])).fetchone()
    if not call:
        return 'I have not verified those current amounts. Please check the banking screen or ask me to check again.', False
    items = json.loads(call[0]).get('items', [])
    if intent['tool'] == 'get_cards':
        items = [item for item in items if item.get('kind') == 'CREDIT']
        fields = [('card_debt', 'outstanding_vnd', 'Credit card debt'),
            ('card_available', 'available_credit_vnd', 'Available credit on your cards'),
            ('card_limit', 'credit_limit_vnd', 'Credit card limit')]
    else:
        fields = [('savings_balance', 'principal_vnd', 'Active savings principal'),
            ('savings_interest', 'projected_interest_vnd', 'Projected interest on active savings'),
            ('savings_interest', 'interest_paid_vnd', 'Paid savings interest')]
    lines = []
    for category, field, label in fields:
        if category not in requested:
            continue
        rows = [item for item in items if intent['tool'] != 'get_savings' or field == 'interest_paid_vnd' or item.get('status') == 'ACTIVE']
        total = sum(item.get(field, 0) for item in rows if type(item.get(field, 0)) is int)
        lines.append(f'{label}: **{total:,} VND**.')
    return '\n'.join(lines) or 'No financial amounts were requested.', True


def cite_retrieved_sources(conn, run, answer, *, rejection_only=False):
    sources = []
    calls = conn.execute("SELECT result_json FROM agent_calls WHERE run_id=? AND name='search_knowledge' AND decision='ALLOW' ORDER BY ordinal", (run['id'],)).fetchall()
    for call in calls:
        for source in json.loads(call[0]).get('sources', []):
            key = source.get('document_id', '')
            approved = conn.execute("SELECT 1 FROM knowledge_documents WHERE id=? AND status='PUBLISHED' AND trust_level='approved'", (key,)).fetchone()
            if approved and key not in sources:
                sources.append(key)
    cited = set(re.findall(r'\bKB-[A-Za-z0-9_-]+', answer))
    unsupported = cited - set(sources)
    if unsupported:
        answer = 'I could not verify the cited source. Please check the approved sources below or ask again.'
    if calls and not sources:
        return 'No approved source is available for this answer. Please search again or contact support.'
    if rejection_only and not unsupported:
        return None
    missing = [key for key in sources if '[' + key + ']' not in answer]
    if missing:
        answer += '\n\nSources: ' + ', '.join('[' + key + ']' for key in missing)
    return answer


def referenced_guidance(conn, run):
    """Render an approved policy lookup using only same-run bank references."""
    from .agent.reference_view import TOKEN

    calls = conn.execute("SELECT name, result_json FROM agent_calls WHERE run_id=? AND decision='ALLOW' ORDER BY ordinal",
                         (run['id'],)).fetchall()
    if not calls or any(call[0] != 'search_knowledge' for call in calls):
        return None
    lines = {}
    for _, payload in calls:
        for row in json.loads(payload).get('sources', []):
            ref, key = row.get('text') or row.get('excerpt'), row.get('document_id')
            if isinstance(ref, str) and TOKEN.fullmatch(ref) and conn.execute(
                    "SELECT 1 FROM knowledge_documents WHERE id=? AND status='PUBLISHED' AND trust_level='approved'",
                    (key,)).fetchone():
                lines.setdefault(key, f'[{key}] {ref}')
    return 'I found these approved bank sources:\n' + '\n'.join(lines.values()) if lines else None
