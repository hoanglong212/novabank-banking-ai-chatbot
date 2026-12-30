"""Validated customer projections for existing read tools."""
import json
import re
from calendar import month_name
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..posting import business_day


TOOLS = {'transactions': ('get_recent_transactions', 'Activity'), 'tickets': ('get_support_tickets', 'Explore, Help & support'),
         'bills': ('get_bills', 'Explore, Pay bills'), 'card_purchases': ('get_cards', 'Explore, Cards')}
STATUSES = {'transactions': ('pending', 'completed', 'failed'),
            'bills': ('paid', 'unpaid', 'overdue'), 'tickets': ('open', 'in_progress', 'resolved', 'closed'),
            'card_purchases': ('completed',)}


class Filters(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    period: Literal['today', 'yesterday', 'this_month', 'last_month', 'last_7_days',
                    'last_30_days', 'last_weekend', 'this_week', 'this_quarter'] | None
    count: int | None = Field(ge=1, le=50)
    fields: Literal['status', 'amount', 'date'] | None


class MoneyFilters(Filters):
    amount_min: int | None = Field(ge=0, le=10**15)
    amount_max: int | None = Field(ge=0, le=10**15)


class Transactions(MoneyFilters):
    record: Literal['transactions']
    direction: Literal['incoming', 'outgoing'] | None
    status: Literal['pending', 'completed', 'failed'] | None
    order: Literal['newest', 'oldest', 'largest', 'smallest'] | None


class Bills(MoneyFilters):
    record: Literal['bills']
    status: Literal['paid', 'unpaid', 'overdue'] | None
    order: Literal['newest', 'oldest', 'due', 'largest', 'smallest'] | None


class Tickets(Filters):
    record: Literal['tickets']
    status: Literal['open', 'in_progress', 'resolved', 'closed'] | None
    order: Literal['newest', 'oldest'] | None


class CardPurchases(MoneyFilters):
    record: Literal['card_purchases']
    order: Literal['newest', 'oldest', 'largest', 'smallest'] | None


RecordRequest = Annotated[Transactions | Bills | Tickets | CardPurchases, Field(discriminator='record')]
SCHEMAS = {'transactions': Transactions, 'bills': Bills, 'tickets': Tickets, 'card_purchases': CardPurchases}


SMALL = dict(zip('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(), range(20)))
SMALL.update(zip('twenty thirty forty fifty sixty seventy eighty ninety'.split(), range(20, 100, 10)))
SCALE = {'hundred': 100, 'thousand': 1000, 'million': 10**6, 'billion': 10**9}
NUMBER_WORDS = re.compile(r'\b(?:' + '|'.join(SMALL | SCALE) + r')(?:(?:[\s-]+(?:and )?)(?:' + '|'.join(SMALL | SCALE) + r'))*\b', re.I)


def mentioned_numbers(question):
    numbers = {int(s.replace(',', '')) for s in re.findall(r'(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d+)(?!\w|[.,]\d)', question)}
    for phrase in NUMBER_WORDS.findall(question.lower()):
        whole = partial = 0
        for word in re.findall(r'[a-z]+', phrase):
            if word in SMALL:
                partial += SMALL[word]
            elif word == 'hundred':
                partial = max(1, partial) * 100
            elif word in SCALE:
                whole += max(1, partial) * SCALE[word]
                partial = 0
        numbers.add(whole + partial)
    return numbers



# A model proposes filters. Only the words in the bound customer turn can
# support them. These are aliases for the existing read vocabulary.
FILTER_WORDS = {
    'period': {
        'today': r'(?<!day before )today|this day|since midnight',
        'yesterday': r'yesterday|the previous day|(?:the )?day before today',
        'this_month': r'(?:this|current) (?:calendar )?month|since (?:the )?(?:start of (?:this|the) month|month started|(?:this|the) month began|beginning of (?:this|the) month)|so far this month',
        'last_month': r'(?:last|previous|prior) (?:calendar )?month',
        'last_7_days': r'(?:last|past|previous) (?:7|seven) days',
        'last_30_days': r'(?:last|past|previous) (?:30|thirty) days|over the past month',
        'last_weekend': r'(?:last|previous) weekend|(?:last|previous) saturday and sunday',
        'this_week': r'(?:this|current) (?:calendar )?week|since monday',
        'this_quarter': r'(?:this|current) (?:calendar )?quarter',
    },
    'status': {
        'pending': r'pending|unsettled|waiting to settle|still processing|not yet completed',
        'completed': r'completed|settled|finished processing|cleared successfully|processed successfully',
        'failed': r'failed|unsuccessful|rejected|did not complete',
        'paid': r'paid|settled|cleared|did (?:i|we)(?: already)? pay',
        'unpaid': r'unpaid|outstanding|not (?:yet )?paid|still owe|still need paying|remaining (?:balance|amount)',
        'overdue': r'overdue|past[ -](?:their |the )?due(?: date)?|late|missed (?:their |the )?(?:deadline|due date)',
        'open': r'(?<!i )(?<!we )(?<!to )open|awaiting (?:a )?(?:reply|response|answer)|still need (?:a |an )?(?:reply|response|answer)',
        'in_progress': r'in progress|being worked on|under review',
        'resolved': r'resolved',
        'closed': r'closed',
    },
    'direction': {
        'incoming': r'incoming|inbound|credits?(?! card)|credited|deposits? (?:arrived|credited|from|over)|(?:salary|payroll) (?:hit|arrived|posted)|(?:money|funds?) (?:in|received|came in|came into|went into)|receive[ds]?|(?:came|come|went) into',
        'outgoing': r'outgoing|outbound|debits?|debited|money[ -]out|going out of|payment out of|funds? left|left my account|payments? out|withdrawals?|(?:i|we) (?:already )?(?:sent|paid)|made today',
    },
    'order': {
        'newest': r'latest|newest|most recent(?:ly)?|recent first|last (?=(?:\d+ |one |two |three )?(?:transactions?|transfers?|payments?|entries|receipts?|tickets?|purchases?))',
        'oldest': r'earliest(?![ -](?:due|deadlines?))|oldest|first (?:[a-z]+ )?(?:movements?|entries|transfers?|transactions?|cases?)|came first',
        'due': r'(?:by|in order of) (?:their |the )?(?:earliest |next )?(?:due dates?|deadlines?)|due (?:first|soonest)|(?:earliest|next)[ -]due|come(?:s)? up first by due date',
        'largest': r'largest|highest|biggest|greatest|costliest|most expensive|high to low|greatest to least|descending (?:by )?amount',
        'smallest': r'smallest|lowest|least expensive|cheapest|least value|low to high|ascending (?:by )?amount',
    },
    'fields': {
        'status': r'(?:only|just) (?:need )?(?:the |each )?(?:[a-z]+\x27s )?(?:statuses?|states?)|(?:statuses?|states?) (?:only|alone)|(?:is|are|was|were) .{0,45} closed|whether .{0,45} (?:is|was) closed|what(?: is|\x27s) the status|tell me the state',
        'amount': r'(?:only|just) (?:the |its |each )?amounts?|amounts? (?:only|alone)',
        'date': r'(?:only|just) (?:the |its |each )?dates?|dates? (?:only|alone)',
    },
}

BILL_TYPES = {'electricity': r'electric(?:ity)?|power|energy', 'water': 'water',
              'internet': r'internet|broadband|fiber|fibre', 'mobile': r'mobile|phone'}
TOTAL = re.compile(r"\b(?:total(?: value| amount)?|sum|add(?:ed)? (?:up|together)|combined amount|full (?:value|amount)|"
                   r"how much (?:in|did|have|do|was|went|came))\b")
COUNT = re.compile(r'\b(?:how many|count(?: of)?|number of)\b')
WEEKDAYS = tuple('monday tuesday wednesday thursday friday saturday sunday'.split())
MONTHS = {name.lower(): i for i, name in enumerate(month_name) if i}
PAST_WINDOW = re.compile(r'\b(?:last|past|prior|previous|preceding) ([\w -]{1,34}?) (days?|months?)\b')
NAMED_PERIOD = re.compile(
    r'\b(?:(?:in|for|during|from|of|throughout|on|my)\s+|\b(?=\w+(?:\s+\d{4})?\s+'
    r'(?:bills?|invoices?|purchases?|transactions?|transfers?|tickets?)\b))('
    + '|'.join(MONTHS) + r')(?:\s+(\d{4}))?\b')
WEEKDAY = re.compile(r'\b(?:on|last|this|from) (' + '|'.join(WEEKDAYS) + r')\b')
TRANSFER_TYPES = {
    'internal transfers': r'\b(?:internal|within novabank|inside novabank|to (?:other |another )?novabank)\b',
    'external transfers': r'\b(?:external|interbank|to (?:another|other|outside|different) (?:vietnamese )?banks?)\b',
}
MONEY_BOUND = re.compile(r'\b(over|above|more than|exceed(?:s|ing)?|at least|no less than|under|below|less than|at most|no more than)'
                         r'\s+(\d[\d,]{0,19})\s+(?:vnd|dong)\b')


def calendar_filter(words, today):
    monday = today - timedelta(days=today.weekday())
    if re.search(r'\b(?:last|previous|prior) (?:calendar )?week\b', words):
        return 'last week', monday - timedelta(days=7), monday - timedelta(days=1)
    if match := PAST_WINDOW.search(words):
        amount, unit = match.groups()
        numbers = mentioned_numbers(amount)
        if len(numbers) == 1:
            number = next(iter(numbers))
            if unit.startswith('day') and 1 <= number <= 3660:
                return f'last {number} days', today - timedelta(days=number-1), today
            if unit.startswith('month') and 1 <= number <= 120:
                month = today.year * 12 + today.month - number
                return f'last {number} months', today.replace(year=(month-1)//12, month=(month-1)%12+1, day=1), today
    if match := NAMED_PERIOD.search(words):
        name, chosen_year = match.groups()
        month = MONTHS[name]
        year = int(chosen_year) if chosen_year else today.year - int(month > today.month)
        if 1900 <= year <= 9998:
            start = today.replace(year=year, month=month, day=1)
            following = start.replace(month=month+1) if month < 12 else start.replace(year=year+1, month=1)
            return month_name[month] + ' ' + str(year), start, following - timedelta(days=1)
    if match := WEEKDAY.search(words):
        weekday = WEEKDAYS.index(match[1])
        day = today - timedelta(days=(today.weekday()-weekday) % 7)
        if match[0].startswith('last ') and day >= monday:
            day -= timedelta(days=7)
        elif match[0].startswith('this '):
            day = monday + timedelta(days=weekday)
        return match[1], day, day
    return None


def named_counterparty(question):
    # Treat named merchants and recipients as search text, never as a transfer destination or SQL.
    match = re.search(r'\b(?:at|with|from|to)\s+(?:my saved payee\s+)?'
                      r'(["“][^"”]{2,60}["”]|[A-Z][\w&-]+(?:\s+(?!(?:During|Last|This|On|In)\b)[A-Z][\w&-]+){0,4})'
                      r'(?=\s+(?:in|on|during|over|for|last|this)\b|[?.!]|$)', question)
    if match:
        name = match[1].strip('"“”')
        if name.casefold() not in {'novabank', 'vnd'} and name.casefold() not in MONTHS and name.casefold() not in WEEKDAYS:
            return name
    entered = re.search(
        r'\b(?:at|with|(?:to|from) (?:my |the )?(?:payee|recipient))\s+'
        r'((?!(?:my|the|a|an|your|a debit|debit|credit|least|most)\b)[\w&-]+(?: [\w&-]+){0,4}?)'
        r'(?=\s+(?:in|on|during|over|for|last|this)\b|[?.!]|$)', question, re.I)
    return entered[1] if entered else None


def date_range(period, today):
    first = today.replace(day=1)
    yesterday = today - timedelta(days=1)
    last_month = first - timedelta(days=1)
    monday = today - timedelta(days=today.weekday())
    return {'today': (today, today), 'yesterday': (yesterday, yesterday),
            'this_month': (first, today), 'last_month': (last_month.replace(day=1), last_month),
            'last_7_days': (today - timedelta(days=6), today),
            'last_30_days': (today - timedelta(days=29), today),
            'last_weekend': (monday - timedelta(days=2), monday - timedelta(days=1)),
            'this_week': (monday, today),
            'this_quarter': (today.replace(month=1 + 3 * ((today.month - 1) // 3), day=1), today)}[period]


def bank_day():
    return datetime.fromisoformat(business_day(datetime.now(timezone.utc).isoformat())).date()


def supported_filters(plan, question):
    spec = plan.model_dump(exclude_none=True, exclude={'record'})
    words = question.casefold().replace('’', "'")

    def supported(field, value):
        pattern = r'\b(?:' + FILTER_WORDS[field][value] + r')\b'
        return any(
            not re.search(r'\b(?:not(?! only)|without|except|omit|exclude|excluding|leave out|leaving out)'
                          r'(?: (?:the|my|any|all|those|these|already|yet|been|paying))* $', words[:match.start()])
            for match in re.finditer(pattern, words)
        )

    if plan.record == 'bills' and spec.get('status') == 'overdue' and not supported('status', 'overdue'):
        if supported('status', 'unpaid'):
            spec['status'] = 'unpaid'
    if (plan.record == 'bills' and spec.get('status') == 'paid' and supported('status', 'unpaid')
            and not re.search(r'\b(?:already paid|paid and unpaid|unpaid and paid|settled|cleared)\b', words)):
        spec['status'] = 'unpaid'
    for field, value in list(spec.items()):
        if field in FILTER_WORDS and not supported(field, value):
            del spec[field]
    for field in ('period', 'direction', 'status', 'order', 'fields'):
        if field not in spec and field in type(plan).model_fields:
            choices = FILTER_WORDS[field] if field != 'status' else STATUSES[plan.record]
            stated = [value for value in choices if supported(field, value)]
            if len(stated) == 1:
                spec[field] = stated[0]
    spec.pop('count', None)
    if count := re.search(r'\b(?:show|list|first|last|latest|earliest|newest|oldest|top|give me|which)\s+'
                          r'(?:(?:me|the|latest|earliest|first|last|newest|oldest|top) )*'
                          r'(\d+|' + '|'.join(SMALL) + r')\b(?!\s+(?:days?|months?|weeks?|vnd|dong)\b)', words):
        number = next(iter(mentioned_numbers(count[1])), 0)
        if 1 <= number <= 50:
            spec['count'] = number
        if 'order' not in spec and 'earliest' in count[0]:
            spec['order'] = 'oldest'
    if 'order' in spec and 'count' not in spec and re.search(
            r'\b(?:the|my) (?:biggest|largest|smallest|latest|most recent|last|first) (?:\w+ )?(?:transaction|transfer|payment|bill|purchase|receipt|ticket)\b',
            words):
        spec['count'] = 1
    # An amount in a period or result count is not evidence of an amount limit.
    spec.pop('amount_min', None)
    spec.pop('amount_max', None)
    if plan.record != 'tickets':
        for match in MONEY_BOUND.finditer(words):
            comparator, digits = match.groups()
            number = int(digits.replace(',', ''))
            if comparator in {'at least', 'no less than', 'over', 'above', 'more than'} or comparator.startswith('exceed'):
                spec['amount_min'] = number + (comparator not in {'at least', 'no less than'})
            else:
                spec['amount_max'] = number - (comparator not in {'at most', 'no more than'})
    if 'period' not in spec and not re.search(r'\b(?:between|compare|compared with|versus)\b', words):
        if calendar := calendar_filter(words, bank_day()):
            spec['period'] = calendar[0]
    if plan.record == 'bills':
        categories = [category for category, aliases in BILL_TYPES.items()
                      if re.search(r'\b(?:' + aliases + r')\b', words)]
        if len(categories) == 1 and not re.search(r'\b(?:except|exclude|without|not)\b', words):
            spec['bill_type'] = categories[0]
        from ..customer_answers import receipt_for_latest_transaction
        if receipt_for_latest_transaction(question):
            spec.update(status='paid', order='newest', count=1)
    if COUNT.search(words):
        spec['aggregate_count'] = True
    elif plan.record != 'tickets' and TOTAL.search(words):
        spec['total'] = True
    if plan.record in ('transactions', 'card_purchases'):
        if party := named_counterparty(question):
            spec['merchant or payee'] = party
    if plan.record == 'card_purchases':
        types = {kind for kind in ('debit', 'credit') if re.search(r'\b' + kind + r' cards?\b', words)}
        spec['type'] = f'{next(iter(types))} card purchases' if len(types) == 1 else 'card purchases'
    if plan.record == 'transactions':
        if 'direction' not in spec and re.search(r'\b(?:i|we) (?:did |have )?spen[dt]\b|\b(?:my|our) spending\b', words):
            spec['direction'] = 'outgoing'
        for label, pattern in TRANSFER_TYPES.items():
            if re.search(pattern, words):
                spec['type'] = label
                break
        from ..customer_answers import receipt_for_latest_transaction
        if receipt_for_latest_transaction(question):
            spec.update(order='newest', count=1)
    return spec


def structured_filters_requested(tool, question):
    """Decide whether an otherwise empty structured plan has bank-owned filters."""
    record = next((key for key, (name, _) in TOOLS.items() if name == tool), None)
    if record is None:
        return False
    if record == 'card_purchases':
        from .customer_read import CARD_ACTIVITY
        if not CARD_ACTIVITY.search(question.casefold()):
            return False
    schema = SCHEMAS[record]
    plan = schema(record=record, **dict.fromkeys(key for key in schema.model_fields if key != 'record'))
    return bool(supported_filters(plan, question))


def explicit_plan(tool, question):
    """Offer a model-free plan only for a read with a bank-verifiable projection."""
    record = next((key for key, (name, _) in TOOLS.items() if name == tool), None)
    if record is None or not structured_filters_requested(tool, question):
        return None
    schema = SCHEMAS[record]
    plan = schema(record=record, **dict.fromkeys(key for key in schema.model_fields if key != 'record'))
    requested = supported_filters(plan, question)
    if record == 'card_purchases' or {'aggregate_count', 'total', 'type', 'merchant or payee'} & requested.keys() or (
            record in ('tickets', 'bills') and {'status', 'bill_type'} & requested.keys()) or (
            'period' in requested and requested['period'] not in FILTER_WORDS['period']):
        return plan.model_dump()
    return None


def query(conn, owner, plan, question):
    spec = supported_filters(plan, question)
    unapplied = []
    words = question.casefold().replace('’', "'")
    today = bank_day()
    calendar = calendar_filter(words, today)
    if ('period' not in spec and (PAST_WINDOW.search(words) or NAMED_PERIOD.search(words) or
            re.search(r'\b(?:during|since|between|fiscal|last year|this year|billing cycle|this statement)\b', words))):
        unapplied.append('date range requested')
    if re.search(r'\b(?:compare|compared with|higher than|lower than|versus)\b', words):
        unapplied.append('comparison with another period or amount')
    if (plan.record in ('transactions', 'card_purchases') and not spec.get('merchant or payee')
            and re.search(r'\b(?:at|spent on)\s+\w', words)
            and not re.search(r'\b(?:at least|at most|at \d|at the start|at the end|at midnight)\b', words)):
        unapplied.append('merchant or category requested')
    excluded_overdue = (plan.record == 'bills' and spec.get('status') == 'unpaid'
                       and re.search(r'\b(?:except|excluding|without) (?:the )?(?:overdue|past.due)\b', words))
    if excluded_overdue:
        spec['exclude'] = 'overdue bills'
    elif re.search(r'\b(?:except|excluding|leave out)\b', words):
        unapplied.append('exclusion requested')
    if plan.record == 'tickets' and spec.get('fields') == 'amount':
        unapplied.append('fields')
        del spec['fields']
    if plan.record == 'transactions':
        source, ownership, date_key = 'transactions r JOIN accounts a ON a.id=r.account_id', 'a.owner_id', 'r.date'
    elif plan.record == 'card_purchases':
        source, ownership, date_key = 'card_transactions r JOIN cards c ON c.id=r.card_id', 'c.owner_id', 'r.created_at'
    elif plan.record == 'bills':
        source, ownership, date_key = 'bills r', 'r.owner_id', 'r.paid_at' if spec.get('status') == 'paid' else 'r.due_date'
    else:
        source, ownership, date_key = 'support_tickets r', 'r.owner_id', 'r.created_at'
    clauses, values = [ownership + '=?'], [owner]
    status_column = 'r.status'
    if plan.record == 'card_purchases':
        clauses.append("r.kind='CARD_PURCHASE'")
        status_column = "'COMPLETED'"
        if re.search(r'\b(?:pending|unsettled|declined|failed|rejected)\b', words):
            unapplied.append('pending or declined card activity (only posted purchases are available)')
        if spec['type'] != 'card purchases':
            clauses.append('c.kind=?')
            values.append(spec['type'].split()[0].upper())
    elif spec.get('type') in TRANSFER_TYPES:
        clauses.append('EXISTS (SELECT 1 FROM transfers t WHERE t.transaction_id=r.id AND t.from_account=r.account_id AND t.internal=?)')
        values.append(int(spec['type'] == 'internal transfers'))
    if party := spec.get('merchant or payee'):
        if plan.record == 'card_purchases':
            clauses.append('instr(lower(r.merchant),?)>0')
            values.append(party.lower())
        else:
            clauses.append('''(instr(lower(r.description),?)>0
                OR EXISTS (SELECT 1 FROM transfers t WHERE t.transaction_id=r.id AND t.from_account=r.account_id
                           AND instr(lower(t.to_name),?)>0)
                OR EXISTS (SELECT 1 FROM product_transaction_details p WHERE p.transaction_id=r.id
                           AND instr(lower(p.counterparty_name),?)>0))''')
            values.extend((party.lower(),)*3)
    if status := spec.get('status'):
        if status == 'overdue':
            clauses.extend(("r.status='UNPAID'", 'r.due_date<?'))
            values.append(today.isoformat())
        else:
            clauses.append('r.status=?')
            values.append(status.upper())
    if excluded_overdue:
        clauses.append('r.due_date>=?')
        values.append(today.isoformat())
    if direction := spec.get('direction'):
        clauses.append('r.direction=?')
        values.append({'incoming': 'in', 'outgoing': 'out'}[direction])
    if category := spec.get('bill_type'):
        clauses.append('r.category=?')
        values.append(category)
    for key, op in (('amount_min', '>='), ('amount_max', '<=')):
        if key in spec:
            clauses.append('r.amount_vnd' + op + '?')
            values.append(spec[key])
    if period := spec.get('period'):
        lo, hi = calendar[1:] if calendar and calendar[0] == period else date_range(period, today)
        dated_at = plan.record in ('tickets', 'card_purchases') or date_key == 'r.paid_at'
        date_expr = f"date({date_key},'+7 hours')" if dated_at else date_key
        clauses.append(f'{date_expr} BETWEEN ? AND ?')
        values.extend((lo.isoformat(), hi.isoformat()))
    order = spec.get('order')
    if order in ('largest', 'smallest'):
        order_by = 'r.amount_vnd ' + ('DESC' if order == 'largest' else 'ASC')
    elif order == 'due':
        order_by = 'r.due_date ASC'
    else:
        order_by = date_key + (' ASC' if order in ('oldest', 'due') else ' DESC')
    amount_column = ', r.amount_vnd' if plan.record != 'tickets' else ''
    where = f'FROM {source} WHERE {" AND ".join(clauses)}'
    items = conn.execute(f'SELECT r.id,{status_column} AS status,{date_key} AS date{amount_column} {where} ORDER BY {order_by},r.id LIMIT ?',
                         (*values, spec.get('count', 5))).fetchall()
    result = {'items': [dict(row) for row in items], 'record_filter': {'record': plan.record, 'applied': spec, 'unapplied': unapplied}}
    if spec.get('total') and not unapplied:
        count, total = conn.execute(f'SELECT COUNT(*),COALESCE(SUM(r.amount_vnd),0) {where}', values).fetchone()
        result.update(total_vnd=total, matching_records=count)
    elif spec.get('aggregate_count') and not unapplied:
        result['matching_records'] = conn.execute(f'SELECT COUNT(*) {where}', values).fetchone()[0]
    return result


def render(conn, run, plan, vault, *, unfiltered=False):
    from .customer_records import amount, date, identifier, quote
    tool, screen = TOOLS[plan.record]
    row = conn.execute("""SELECT result_json FROM agent_calls WHERE run_id=? AND name=?
                       AND decision='ALLOW' AND reason='AUTHORIZED' ORDER BY ordinal DESC LIMIT 1""",
                       (run['id'], tool)).fetchone()
    result = json.loads(row[0]) if row else {}
    observed = result.get('record_filter')
    if not isinstance(observed, dict) or observed.get('record') != plan.record:
        return f'I could not verify your {plan.record}. Open {screen} to check.'
    applied = observed['applied']
    labels = ', '.join(f'{key.replace("_", " ")} = {quote(value, vault) if key == "merchant or payee" else value}'
                       for key, value in applied.items() if key not in ('aggregate_count', 'total'))
    lines = [f'Your {plan.record.replace("_", " ")}.' + (f' Filter: {labels}.' if labels else '')]
    if unfiltered and not applied:
        lines.append('No filter was applied.')
    if observed['unapplied']:
        lines.append('Not applied: ' + ', '.join(observed['unapplied']) + '.')
        if applied.get('total') or applied.get('aggregate_count'):
            lines.append(f'I could not calculate the requested figure. Check {screen}.')
            return '\n'.join(lines)
    if applied.get('total') and type(result.get('total_vnd')) is int and type(result.get('matching_records')) is int:
        lines.append(f"Total across {result['matching_records']} matching records: {amount(result['total_vnd'])}.")
        return '\n'.join(lines)
    if applied.get('aggregate_count') and type(result.get('matching_records')) is int:
        lines.append(f"Matching records: {result['matching_records']}.")
        return '\n'.join(lines)
    for item in result['items']:
        key = identifier(vault.restore(str(item['id'])), r'(?:BILL|TX|TKT|TICKET|INVOICE)')
        values = {'date': date(item['date']), 'amount': amount(item.get('amount_vnd')),
                  'status': item['status'] if str(item['status']).lower() in STATUSES[plan.record] else ''}
        parts = [key, *([values[applied['fields']]] if applied.get('fields') else values.values())]
        lines.append(' · '.join(v for v in parts if v) or 'Matching record.')
    if not result['items']:
        lines.append('No matching records were returned.')
    return '\n'.join(lines)
