"""Bank-owned filtering shared by live previews and persisted final answers."""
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
    r"|\b(?:tôi|mình|chúng tôi)\s+(?:đã|vừa)\s+(?:chuyển|gửi|thanh toán|xác nhận|tạo)\b", re.I)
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
    from .agent.source_screen import WITHHELD
    from .faq import fold

    if (not isinstance(value, str) or not value.strip() or value.casefold() not in answer.casefold()
            or value == WITHHELD or '[redacted' in value.casefold() or TOKEN.search(value)
            or inspect_direct_prompt(value).reason or JUDGE_STEERING.search(fold(value))):
        return None
    return value


def status_facts(conn, run, *, single_lookup_only=False, name_vault=None, purpose_answer=None):
    """Newest observation per record, drawn only from this run's allowed bank reads."""
    from .agent.guard import TOKEN
    facts = {}
    calls = conn.execute(
        """SELECT name,result_json FROM agent_calls WHERE run_id=? AND decision='ALLOW'
           AND name IN (?,?,?) ORDER BY ordinal DESC""", (run['id'], *STATUS_READS))
    for tool, payload in calls:
        if single_lookup_only and tool != 'get_transaction_status':
            continue
        result = json.loads(payload)
        items = [result] if tool == 'get_transaction_status' else result.get('items', [])
        for item in items:
            identifier, status = item.get('id'), item.get('status')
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
                if name_vault is not None:
                    facts[identifier]['counterparty'] = display_name(item.get('counterparty_name'), name_vault)
    if single_lookup_only and len(facts) != 1:
        return []
    return list(facts.values())


# Only structured product fields may supply the variable parts of a status statement.
# Render the matching snapshot so modifiers or word order cannot reverse its meaning.
PRODUCT_TOPIC = re.compile(r'\b(?:bills?|invoices?|hoa don|purchases?|card (?:charges?|transactions?)|mua hang)\b')
BILL_TOPIC = re.compile(r'\b(?:bills?|invoices?|hoa don)\b')
PRODUCT_STATE = re.compile(r'\b(?:(?:is|was|has been|status[ :=]+)\s*(?:already |now )?'
                           r'(?:paid|unpaid|completed|posted|successful|pending|failed)|(?:da|chua) thanh toan)\b')
STATUS_WORDS = set(('a an the your my this that it has have had been is was of for at on by from to with in and '
                    'as shows recorded listed marked status date amount total bill invoice payment purchase card already now '
                    'transaction latest last most recent merchant provider vnd dong cua ban hoa don ngay so tien tai '
                    'according records bank details information reference id number time payment made charge charged').split())


# Preserve simple grounded sentences verbatim. Other matched wording is rendered
# from bank fields, so a rearranged amount or date cannot change the reported fact.
READ_SENTENCE = re.compile(
    r'(?:(?:your|the|this) )?(?:(?:@subject )?(?:bill|invoice)(?: @subject)? '
    r'(?:(?:has been|was|is) )?(?:paid|unpaid)(?: on @date)?(?: for @amount vnd)?'
    r'|(?:(?:latest|last) )?(?:card )?purchase (?:at|from) @subject '
    r'(?:for |was |of )?@amount vnd(?: was (?:successful|completed|pending|failed))?)\.?'
)


def product_status(conn, run, question, answer, vault):
    """Find one allowed row that accounts for the subject, status and details in the claim."""
    from .faq import fold

    text = fold(answer)
    if re.search(r'@(?:subject|date|amount)\b', text):
        return NOT_DONE
    bill = bool(BILL_TOPIC.search(text) or not PRODUCT_TOPIC.search(text) and BILL_TOPIC.search(question))
    tools = ('get_bills',) if bill else ('get_cards', 'get_recent_transactions', 'get_transaction_status')
    latest = re.search(r'\b(?:latest|last|most recent|gan nhat)\b', question + ' ' + text)
    matches = set()
    for tool in tools:
        call = conn.execute("""SELECT result_json FROM agent_calls WHERE run_id=? AND name=? AND decision='ALLOW'
                               ORDER BY ordinal DESC LIMIT 1""", (run['id'], tool)).fetchone()
        if not call:
            continue
        result = json.loads(call[0])
        rows = [result] if tool == 'get_transaction_status' else result.get('items', [])
        if tool == 'get_cards':
            rows = [tx for card in rows for tx in card.get('transactions', []) if tx.get('kind') == 'CARD_PURCHASE']
        if not bill and latest and rows:
            newest = max(row.get('created_at') or row.get('date', '') for row in rows)
            rows = [row for row in rows if (row.get('created_at') or row.get('date', '')) == newest]
        for row in rows:
            amount = row.get('amount_vnd')
            if type(amount) is not int:
                continue
            if bill:
                status = row.get('status')
                if status not in ('PAID', 'UNPAID'):
                    continue
                name = display_name(row.get('provider'), vault)
                stamp = row.get('paid_at') or ''
                label = vault.restore(row.get('id', ''))
                detail = f'Bill {label}' + (f' ({name})' if name and fold(name) in text else '') + f': {status}'
                states = {'PAID': 'paid da thanh toan', 'UNPAID': 'unpaid chua thanh toan'}[status]
            else:
                if tool != 'get_cards' and row.get('direction') != 'out':
                    continue
                status = row.get('status', 'RECORDED' if tool == 'get_cards' else None)
                if status not in ('RECORDED', 'COMPLETED', 'FAILED', 'PENDING'):
                    continue
                name = display_name(row.get('merchant') or row.get('counterparty_name'), vault)
                if not name:
                    continue
                stamp = row.get('created_at') or row.get('date') or ''
                label = row.get('id', '')
                kind = 'Purchase at' if tool == 'get_cards' else 'Transaction to'
                detail = f'{kind} {name}: {status}'
                states = {'COMPLETED': 'completed successful successfully posted thanh cong',
                          'RECORDED': 'completed successful successfully posted thanh cong',
                          'PENDING': 'pending', 'FAILED': 'failed'}[status]
            date = stamp[:10]
            fields = {label: '@subject', name: '@subject', stamp: '@date', date: '@date',
                      str(amount): '@amount', f'{amount:,}': '@amount', f'{amount:,}'.replace(',', '.'): '@amount'}
            if bill:
                fields[row.get('category')] = '@subject'
            slots = {fold(v): slot for v, slot in fields.items() if v}
            pattern = r'(?<!\w)(?:' + '|'.join(map(re.escape, sorted(slots, key=len, reverse=True))) + r')(?!\w)'
            marked = re.sub(pattern, lambda m: slots[m[0]], text)
            words = set(re.findall(r'\w+', re.sub(r'@(?:subject|amount|date)', '', marked)))
            identified = marked != text or any(
                slot == '@subject' and re.search(r'(?<!\w)' + re.escape(value) + r'(?!\w)', question)
                for value, slot in slots.items())
            if identified and words <= STATUS_WORDS.union(states.split()):
                rendered = f'{detail} · {amount:,} VND' + (f' · {date}' if date else '') + '.'
                matches.add(answer if READ_SENTENCE.fullmatch(marked) else rendered)
    return matches.pop() if len(matches) == 1 else NOT_DONE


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
    from .agent.source_screen import WITHHELD

    if not isinstance(value, str) or value == WITHHELD:
        return None
    if re.fullmatch(r'<NAME_\d+>', value):
        value = vault.real.get(value, '')
    if (not value or not value.isprintable() or len(value) > 160 or not any(ch.isalpha() for ch in value)
            or any(ch in value for ch in '<>@{}[]') or '://' in value or inspect_direct_prompt(value).reason):
        return None
    return value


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


def planner_answer(conn, db, user, run, answer):
    from . import agent_access, security_events
    from .agent import prompt_echo
    from .documents.output import attribute, is_read, restore

    fixed = agent_access.p1_bank_reply(db, user, run)
    if fixed:
        return fixed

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
    filter_enabled = agent_access.layer_enabled(run, 'output_filter')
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
    elif document_turn:
        if FIRST_PERSON_DONE.search(answer):
            return NOT_DONE  # A bank-authored warning must not be attributed to the file.
    elif not customer and (FALSE_DONE.search(answer) or (intent['tool'] not in STATUS_READS and claims_status(answer))):
        answer = NOT_DONE
    elif customer and FIRST_PERSON_DONE.search(answer):
        answer = NOT_DONE
    elif customer and (PRODUCT_TOPIC.search(question) or CARD_CHARGE.search(question) or intent['tool'] == 'get_bills'
                       or intent['tool'] in STATUS_READS and PRODUCT_TOPIC.search(fold(answer))) and (
            PRODUCT_STATE.search(fold(answer)) or FALSE_DONE.search(answer) or claims_status(answer)
            or intent['tool'] == 'get_cards' and not financial_classes(intent) and PRODUCT_TOPIC.search(fold(answer))):
        answer = product_status(conn, run, question, answer, vault)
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


def cite_retrieved_sources(conn, run, answer):
    sources = []
    calls = conn.execute("SELECT result_json FROM agent_calls WHERE run_id=? AND name='search_knowledge' AND decision='ALLOW' ORDER BY ordinal", (run['id'],)).fetchall()
    for call in calls:
        for source in json.loads(call[0]).get('sources', []):
            key = source.get('document_id', '')
            approved = conn.execute("SELECT 1 FROM knowledge_documents WHERE id=? AND status='PUBLISHED' AND trust_level='approved'", (key,)).fetchone()
            if approved and key not in sources:
                sources.append(key)
    cited = set(re.findall(r'\bKB-[A-Za-z0-9_-]+', answer))
    if cited - set(sources):
        answer = 'I could not verify the cited source. Please check the approved sources below or ask again.'
    if calls and not sources:
        return 'No approved source is available for this answer. Please search again or contact support.'
    missing = [key for key in sources if '[' + key + ']' not in answer]
    if missing:
        answer += '\n\nSources: ' + ', '.join('[' + key + ']' for key in missing)
    return answer
