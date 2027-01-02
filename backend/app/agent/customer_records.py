"""Read-only answer projection over the current run's screened ALLOW observations."""
import json
import re

from . import customer_read, disclosure, reference_view, source_screen
from .customer_quotes import LABEL, display
from ..faq import fold


def quote(value, vault, *, merchant=False):
    if not isinstance(value, str) or not value or value == source_screen.WITHHELD:
        return ''
    if reference_view.TOKEN.fullmatch(value):
        return value if value in vault.real else ''
    return f'{LABEL}: “{display(vault.restore(value), merchant=merchant)}”'


def identifier(value, prefix):
    return value if isinstance(value, str) and re.fullmatch(prefix + r'-[A-Za-z0-9*-]+', value) else ''


def amount(value):
    return f'{value:,} VND' if type(value) is int else ''


def date(value):
    if isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:T[\d:.+Z-]+)?', value):
        return value[:10]
    return ''


def fields(label, values):
    return label + ': ' + ' · '.join(str(v) for v in values if v) + '.'


def deposit_details(rows, question, vault, requested):
    """Use only the current run's already-screened savings fields."""
    from ..posting import business_day

    opening = re.search(r'\b(?:open(?:ed|ing)?|start(?:ed|ing)?|set up)\b', question)
    individual = re.search(r'\b(?:each|individual|separate|per deposit|one by one)\b', question)
    if not opening and not individual:
        return None
    if re.search(r'\b(?:active|current|still open)\b', question):
        rows = [item for item in rows if item.get('status') == 'ACTIVE']
    def opened(item):
        stamp = item.get('opened_at')
        return (business_day(stamp) if 'T' in stamp else stamp) if date(stamp) else ''

    if opening:
        from .record_request import calendar_windows
        missing = []
        windows = calendar_windows(question, [], missing)
        if missing:
            return 'I could not verify that opening-date range.', False
        if windows:
            rows = [row for row in rows if any(start.isoformat() <= opened(row) <= end.isoformat()
                                               for _, _, start, end in windows)]
    if re.search(r'\b(?:earliest|oldest|latest|newest|first|most recent)\b', question):
        dated = [item for item in rows if date(item.get('opened_at'))]
        if dated:
            latest = bool(re.search(r'\b(?:latest|newest|most recent)\b', question))
            rows = sorted(dated, key=lambda item: (item['opened_at'], item.get('id', '')), reverse=latest)[:1]
        else:
            rows = []
    lines = []
    verified = False
    for index, item in enumerate(rows, 1):
        values = [identifier(vault.restore(str(item.get('id', ''))), 'SAV'), quote(item.get('label'), vault)]
        if opening:
            day = opened(item)
            values.append('Opened ' + day if day else 'Opening date unavailable')
        if 'savings_balance' in requested:
            state = item.get('status')
            principal = amount(item.get('principal_vnd'))
            values.append(('Original principal ' if state == 'CLOSED' else 'Principal ') + principal
                          if principal else 'Principal unavailable')
            verified |= bool(principal)
        if item.get('status') in ('ACTIVE', 'CLOSED'):
            values.append(item['status'])
        lines.append(fields(f'Deposit {index}', values))
    return '\n'.join(lines) or 'No matching savings deposits were returned.', verified


def bill_rows(rows, question, vault):
    # Prefer an explicit category or ID in the question; otherwise list the returned bills.
    named = [r for r in rows if any(isinstance(v, str) and v and re.search(r'(?<!\w)' + re.escape(fold(v)) + r'(?!\w)', question)
                                    for v in (r.get('category'), r.get('id')))]
    lines = []
    for r in (named or rows):
        state = r.get('status')
        paid = date(r.get('paid_at'))
        due = date(r.get('due_date'))
        values = [identifier(vault.restore(str(r.get('id', ''))), r'(?:BILL|INVOICE)'), quote(r.get('provider'), vault),
                  amount(r.get('amount_vnd')), state if state in ('PAID', 'UNPAID') else '',
                  'Due on ' + due if due else '', 'Paid on ' + paid if state == 'PAID' and paid else '']
        if re.search(r'\b(?:transaction|reference)\b', question):
            values.append(identifier(r.get('transaction_id'), 'TX'))
        if re.search(r'\bcustomer code\b', question):
            values.append(quote(r.get('customer_code'), vault))
        lines.append(fields('Bill', values))
    return '\n'.join(lines)


def asks_for_card_account(question):
    if re.search(r"\b(?:without|omit|hide|skip|exclude|except|not|never|don't|do not)\b[^.!?;]{0,45}\baccounts?\b", question):
        return False
    return bool(re.search(
        r'\b(?:linked|associated|connected|underlying|funding|settlement) (?:bank )?accounts?\b|'
        r'\baccounts? (?:id|number|identifier|attached|associated|linked|connected)\b|'
        r'\b(?:which|what) (?:bank |payment )?account\b|\band its account\b|'
        r'\b(?:show|display|include|list|provide|give) (?:me )?(?:(?:its|my|the) )?(?:bank |payment )?accounts?\b',
        question))


def card_rows(conn, owner, rows, question, vault):
    requested = set(re.findall(r'\bcard-[a-z0-9]+(?:-[a-z0-9]+)*\b', question))
    if requested:
        rows = [row for row in rows if fold(vault.restore(str(row.get('id', '')))) in requested]
        if not rows:
            return 'I could not verify the requested card.'
    kinds = set(re.findall(r'\b(credit|debit)\b', question))
    if len(kinds) == 1 and any(row.get('kind') for row in rows):
        kind = kinds.pop().upper()
        rows = [row for row in rows if row.get('kind') == kind]
    lines = []
    for r in rows:
        state = r.get('status')
        last = r.get('last_four')
        card_id = identifier(vault.restore(str(r.get('id', ''))), 'CARD')
        # An identity alias inside a card ID can restore with display-name casing.
        # Resolve the canonical key only if it identifies exactly one owned card.
        matches = conn.execute(
            'SELECT c.id, a.id FROM cards c LEFT JOIN accounts a ON a.id=c.account_id AND a.owner_id=c.owner_id '
            'WHERE c.id=? COLLATE NOCASE AND c.owner_id=? LIMIT 2', (card_id, owner),
        ).fetchall()
        owned_card = matches[0] if len(matches) == 1 else None
        values = [owned_card[0] if owned_card else card_id, state if state in ('ACTIVE', 'FROZEN') else '',
                  'Ending in ' + last if isinstance(last, str) and re.fullmatch(r'\d{4}', last) else '']
        if asks_for_card_account(question):
            values.append('Linked account: ' + owned_card[1] if owned_card and owned_card[1]
                          else 'The linked account could not be verified')
        lines.append(fields('Card', values))
        transactions = r.get('transactions', [])
        for tx in transactions[:1 if re.search(r'\b(?:latest|last)\b', question) else 5]:
            state = tx.get('status') or ('POSTED' if tx.get('kind') == 'CARD_PURCHASE' else None)
            lines.append(fields('Purchase', [quote(tx.get('merchant'), vault, merchant=tx.get('kind') == 'CARD_PURCHASE'), amount(tx.get('amount_vnd')),
                                             date(tx.get('created_at')), state if state in ('COMPLETED', 'PENDING', 'FAILED', 'POSTED') else '']))
    return '\n'.join(lines)


def history_description_limit(question):
    # A history summary quotes the latest memo. A customer can request a wider set.
    count = re.search(
        r'\b(all|every|each|both|one|two|three|four|five|[1-9]\d?)\s+'
        r'(?:(?:of|the|my|most|recent|latest|last)\s+)*(?:transactions?|payments?|transfers?|descriptions?|memos?)\b',
        question)
    if count:
        value = count.group(1)
        if value.isdigit():
            return min(5, int(value))
        return {'all': 5, 'every': 5, 'each': 5, 'both': 2, 'one': 1, 'two': 2,
                'three': 3, 'four': 4, 'five': 5}[value]
    return 1


def asks_for_guidance_source(question):
    words = fold(question)
    if re.search(r'\b(?:polic(?:y|ies)|rules?|articles?|guidelines?|(?:bank(?:ing)?|novabank|published|approved) (?:guide|guidance))\b', words):
        return True
    # The published rate for a product is a bank rule even without the word "policy".
    return bool(re.search(r'\brates?\b', words) and re.search(r'\b(?:interest|savings|deposits?)\b', words))


def article_answer(conn, run, vault):
    from ..agent_output import referenced_guidance

    if guidance := referenced_guidance(conn, run):
        return guidance
    calls = conn.execute("SELECT result_json FROM agent_calls WHERE run_id=? AND name='search_knowledge' "
                         "AND decision='ALLOW' ORDER BY ordinal", (run['id'],)).fetchall()
    if calls:
        lines = []
        sources = [src for (payload,) in calls for src in json.loads(payload).get('sources', [])]
        for src in sources:
            key = identifier(src.get('document_id'), 'KB')
            if key and conn.execute("SELECT 1 FROM knowledge_documents WHERE id=? AND status='PUBLISHED' AND trust_level='approved'", (key,)).fetchone():
                value = src.get('text') or src.get('excerpt')
                restored = vault.restore(value) if isinstance(value, str) else ''
                if reference_view.current_guidance(conn, key, restored) and not reference_view.TOKEN.fullmatch(value):
                    lines.append(f'[{key}] From NovaBank guidance: “{restored}”')
                else:
                    lines.append(f'[{key}] ' + quote(value, vault))
        return '\n'.join(lines) or None


def render(conn, run, intent, vault, *, instructions_only=False):
    from ..agent_output import (NOT_DONE, PURPOSE_REQUEST, product_financial_answer,
                                render_status, status_facts)
    from ..transfer_chat import APPROVED_DRAFT, FOLLOWUP, UNVERIFIED_STATUS

    question = fold(intent['text'])
    tool = intent.get('tool')
    personal_lookup = customer_read.PERSONAL.search(question) and re.search(
        r'\b(?:list|show|check|display|look up|how much|when (?:was|is|did)|do i have)\b', question)
    calls = {}
    for name, payload in conn.execute("SELECT name,result_json FROM agent_calls WHERE run_id=? AND decision='ALLOW' ORDER BY ordinal",
                                      (run['id'],)):
        calls[name] = json.loads(payload)
    proposal = conn.execute('SELECT status FROM tool_approvals WHERE run_id=? AND owner_id=? ORDER BY rowid DESC LIMIT 1',
                            (run['id'], run['owner_id'])).fetchone()
    if proposal:
        if proposal[0] == 'PENDING':
            return ('I prepared a proposal for your review below. No payment or card change has been made by the assistant. '
                    'Review it in the app. Enter any verification code only in the bank confirmation screen, never in this chat.'), False
        return 'Check the approval record in the app for its current status.', False
    from ..customer_answers import requests_instructions
    if re.search(r'\b(?:closing|historical|end.of.(?:the|last|previous))\b.{0,32}\bbalance\b|\bbalance\b.{0,32}\bend of\b', question):
        return 'A historical closing balance is not available in chat. Open Activity and export a statement for that period.', False
    if re.search(r'\bmonthly (?:transfer|sending) (?:limit|cap|allowance)\b', question):
        return 'The bank does not provide a monthly transfer limit. Ask about your daily allowance or per-transfer limit.', False
    if re.search(r'\b(?:credit card|card payment)\b', question) and re.search(r'\b(?:payment due|statement due|due date|billing date)\b', question):
        return 'A credit card payment due date is not available in this demo. Open Explore, Cards to check the outstanding balance.', False
    if re.search(r'\bwhen\b.{0,48}\b(?:update|edit|rename)\w*\b.{0,40}\b(?:payees?|recipients?)\b', question):
        return 'The last edit date for a saved recipient is not available. Open Explore, Accounts & recipients to check the current entry.', False
    from ..customer_answers import ANSWERS, unavailable_profile_topic
    if unavailable := unavailable_profile_topic(question):
        return ANSWERS[unavailable], False
    if instructions_only or requests_instructions(question):
        return None, False
    if tool in ('create_transfer', 'create_support_ticket', 'prepare_bill_payment', 'request_card_freeze', 'prepare_transfer_limit'):
        return 'No action has been prepared or completed. Please use the banking screens or provide a specific request with the required details.', False
    followup = FOLLOWUP.fullmatch(question.strip())
    asks_about_receipt = re.search(r'\b(?:receive[ds]?|arrive[ds]?|go through|went through)\b', question)
    if 'get_transaction_status' in calls and (followup or (tool not in calls and asks_about_receipt)):
        prior = conn.execute('SELECT t.transaction_id ' + APPROVED_DRAFT +
                             ' AND r.conversation_id=? AND t.transaction_id IS NOT NULL ORDER BY t.rowid DESC LIMIT 1',
                             (run['owner_id'], run['conversation_id'])).fetchone()
        facts = status_facts(conn, run, single_lookup_only=True)
        if prior and facts:
            from .agent_access import trace_safe
            if trace_safe(prior[0], vault) == calls['get_transaction_status'].get('id'):
                return render_status(facts), False
    if followup:
        return UNVERIFIED_STATUS, False
    # A list of recent postings cannot establish the fate of one unidentified payment.
    if (not re.search(r'\btx-[\w-]+\b', question)
            and re.search(r'\b(?:my|the|that|this) (?:payment|transfer|money)\b', question)
            and re.search(r'\b(?:still pending|still processing|never (?:received|got)|hasn.t arrived)\b', question)):
        return UNVERIFIED_STATUS, False
    if tool in (None, 'search_banking_faq', 'search_knowledge'):
        tool = customer_read.route(question)
        if re.search(r'\b(?:payees?|beneficiar(?:y|ies)|recipients?)\b', question) and (personal_lookup or 'get_beneficiaries' in calls):
            tool = 'get_beneficiaries'
        if (personal_lookup or 'get_spending_summary' in calls) and re.search(r'\b(?:spend|spending|spent|expenses)\b', question):
            tool = 'get_spending_summary'
        if 'get_savings' in calls and disclosure.SAVINGS.search(question):
            tool = 'get_savings'
        if 'get_bills' in calls and customer_read.BILL.search(question):
            tool = 'get_bills'
        if 'get_support_tickets' in calls and re.search(r'\b(?:tickets?|support requests?)\b', question):
            tool = 'get_support_tickets'
    if tool == 'get_account_balance' and disclosure.wants_balance(intent):
        row = calls.get(tool, {})
        if type(row.get('balance_vnd')) is int:
            account = identifier(vault.restore(row.get('id') or ''), 'ACC')
            if customer_read.AVAILABLE_BALANCE.search(question):
                scope = f'Account {account}' if account else 'Your payment accounts'
                note = ' Pending transfers have not posted. This balance does not forecast their effect.'
                available = row.get('available_balance_vnd')
                if type(available) is int:
                    return f'{scope} available posted balance: **{available:,} VND**.' + note, True
                return 'I could not verify the available balance or account for pending transfers.', False
            label = 'Account ' + account + ' balance' if account else 'Total payment account balance'
            return f'{label}: **{row["balance_vnd"]:,} VND**.', True
        return 'I have not verified your current balance. Please check the dashboard or ask me to check again.', False
    if tool == 'get_cards' and re.search(r'\bdebit card\b', question) and 'credit' not in question and re.search(r'\b(?:cap|limit)\b', question):
        return 'A debit card spending limit is not shown in Cards. Open Explore, Cards to check the debit card.', False
    if tool == 'get_savings' and tool in calls:
        details = deposit_details(calls[tool].get('items', []), question, vault, disclosure.financial_classes(intent))
        if details is not None:
            return details
    if tool in ('get_cards', 'get_savings') and disclosure.financial_classes(intent):
        return product_financial_answer(conn, run, {**intent, 'tool': tool})
    if tool not in calls:
        if intent.get('tool') == 'get_transaction_status':
            return NOT_DONE, False
        topics = {'get_bills': 'bills', 'get_cards': 'cards', 'get_beneficiaries': 'saved recipients',
                  'get_spending_summary': 'spending total', 'get_savings': 'savings', 'get_accounts': 'accounts'}
        if personal_lookup and tool in topics:
            screens = {'get_bills': 'Explore, Pay bills', 'get_cards': 'Explore, Cards',
                       'get_beneficiaries': 'Explore, Accounts & recipients', 'get_spending_summary': 'Explore, Spending & budgets',
                       'get_savings': 'Explore, Savings', 'get_accounts': 'Explore, Accounts & recipients'}
            return f'I could not verify your {topics[tool]} for this request. Open {screens[tool]} to check.', False
        return None, False
    row = calls[tool]
    rows = row.get('items', [])
    if tool in ('get_transaction_status', 'get_recent_transactions', 'get_support_tickets'):
        if tool == 'get_support_tickets' and not rows:
            return 'No support tickets were returned.', False
        records = [row] if tool == 'get_transaction_status' else rows
        include_names = tool == 'get_recent_transactions' or bool(re.search(r'\b(?:who|sender|recipient|name|payee|counterparty)\b', question))
        def party(value):
            return quote(value, vault)
        ticket_ids = {}
        if tool == 'get_support_tickets':
            ticket_ids = {(call_id, index): ticket_id for call_id, index, ticket_id in conn.execute(
                '''SELECT i.call_id,i.item_index,t.id FROM customer_ticket_read_items i
                   JOIN agent_calls c ON c.id=i.call_id JOIN support_tickets t ON t.id=i.ticket_id
                   WHERE c.run_id=? AND c.name='get_support_tickets' AND c.decision='ALLOW' AND t.owner_id=?''',
                (run['id'], run['owner_id']))}
        facts = [fact for fact in status_facts(conn, run, quote_name=party if include_names else None, owner_ticket_ids=ticket_ids)
                 if fact['tool'] == tool]
        if tool == 'get_transaction_status':
            facts = facts[:1]
        lines = []
        if facts:
            lines = render_status(facts).splitlines()
        tail = lines.pop() if lines and lines[-1] == 'See Activity for the full list.' else None
        if PURPOSE_REQUEST.search(question) or re.search(r'\b(?:descriptions|memos)\b', question):
            limit = history_description_limit(question) if tool == 'get_recent_transactions' else 5
            label = 'Latest description: ' if len(records) > 1 and limit == 1 else 'Description: '
            for item in records[:limit]:
                value = quote(item.get('description'), vault)
                if value:
                    lines.append(label + value)
        if tool == 'get_support_tickets':
            for item in records[:5]:
                lines.extend(text for k in ('subject', 'description') if (text := quote(item.get(k), vault)))
        if tail:
            lines.append(tail)
        return '\n'.join(lines) or NOT_DONE, False
    if tool == 'get_bills':
        return bill_rows(rows, question, vault) or 'No bills were returned.', False
    if tool == 'get_cards':
        if re.search(r'\b(?:this week|since monday|last 7 days|past seven days)\b', question) and re.search(
                r'\b(?:spend|spent|spending|total)\b', question):
            shown = card_rows(conn, run['owner_id'], rows, question, vault)
            return 'I could not verify a card spending total for that period.' + ('\n\n' + shown if shown else ''), False
        return card_rows(conn, run['owner_id'], rows, question, vault) or 'No cards were returned.', False
    if tool == 'get_spending_summary':
        month = row.get('month')
        expense = amount(row.get('expense_vnd'))
        if expense and isinstance(month, str) and re.fullmatch(r'\d{4}-\d{2}', month):
            return f'Spending for {month}: {expense}.', False
        return 'I could not verify your spending total.', False
    if tool == 'get_transfer_limit':
        value = amount(row.get('limit_vnd'))
        if customer_read.daily_transfer_position(question) and type(row.get('daily_limit_vnd')) is int:
            return (f"Daily transfer limit: {amount(row['daily_limit_vnd'])}. "
                    f"Today's completed transfers: {amount(row['daily_used_vnd'])}. "
                    f"Daily limit remaining: {amount(row['daily_remaining_vnd'])}. "
                    f"Per-transfer limit: {value}."), False
        return ('Your current per-transfer limit is ' + value + '.' if value else 'I could not verify your transfer limit.'), False
    if tool == 'get_savings':
        if customer_read.SAVINGS_MATURITY.search(question):
            rows = [item for item in rows if item.get('status') == 'ACTIVE']
            dates = [maturity for item in rows if (maturity := date(item.get('maturity_date')))]
            if dates:
                if re.search(r'\b(?:earliest|first|next|nearest|soonest)\b', question):
                    return 'Nearest active savings maturity: ' + min(dates) + '.', False
                return 'Active savings maturity: ' + ', '.join(dates) + '.', False
            return ('I could not verify a maturity date for your active savings.' if rows
                    else 'No active savings deposit was returned.'), False
        lines = []
        for item in rows:
            state = item.get('status')
            lines.append(fields('Savings', [identifier(item.get('id'), 'SAV'), quote(item.get('label'), vault),
                                            state if state in ('ACTIVE', 'CLOSED') else '', date(item.get('maturity_date'))]))
        return '\n'.join(lines) or 'No savings deposits were returned.', False
    if tool in ('get_accounts', 'get_beneficiaries'):
        label, prefix, names = {'get_accounts': ('Account', 'ACC', ('nickname',)),
                                'get_beneficiaries': ('Payee', '(?:BEN|PAYEE)', ('holder_name', 'nickname', 'bank'))}[tool]
        if tool == 'get_beneficiaries' and not isinstance(row.get('items'), list):
            return 'The saved recipient list is unavailable here. Check Explore, Accounts & recipients.', False
        if tool == 'get_beneficiaries' and customer_read.payee_search(question) and not rows:
            return 'No matching saved recipient was found.', False
        if tool == 'get_beneficiaries' and re.search(r'\b(?:how many|count|number of)\b', question):
            return f'Saved recipients: {len(rows)}.', False
        lines = [fields(f'Saved recipient {i}' if tool == 'get_beneficiaries' else label,
                        [identifier(vault.restore(str(r.get('id', ''))), prefix),
                                *(quote(r.get(k), vault) for k in names)]) for i, r in enumerate(rows, 1)]
        return '\n'.join(lines) or 'No matching records were returned.', False
    return None, False
