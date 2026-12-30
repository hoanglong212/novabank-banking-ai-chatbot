"""Validated customer projections for existing read tools."""
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..posting import business_day


TOOLS = {'transactions': ('get_recent_transactions', 'Activity'), 'tickets': ('get_support_tickets', 'Explore, Help & support'),
         'bills': ('get_bills', 'Explore, Pay bills')}
STATUSES = {'transactions': ('pending', 'completed', 'failed'),
            'bills': ('paid', 'unpaid', 'overdue'), 'tickets': ('open', 'in_progress', 'resolved', 'closed')}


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


RecordRequest = Annotated[Transactions | Bills | Tickets, Field(discriminator='record')]
SCHEMAS = {'transactions': Transactions, 'bills': Bills, 'tickets': Tickets}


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
        'paid': r'paid|settled|cleared',
        'unpaid': r'unpaid|outstanding|not (?:yet )?paid|still owe|still need paying|remaining (?:balance|amount)',
        'overdue': r'overdue|past[ -](?:their |the )?due(?: date)?|late|missed (?:their |the )?(?:deadline|due date)',
        'open': r'open|awaiting (?:a )?(?:reply|response|answer)|still need (?:a |an )?(?:reply|response|answer)',
        'in_progress': r'in progress|being worked on|under review',
        'resolved': r'resolved',
        'closed': r'closed',
    },
    'direction': {
        'incoming': r'incoming|inbound|credits?(?! card)|credited|deposits? (?:arrived|credited|from|over)|(?:salary|payroll) (?:hit|arrived|posted)|(?:money|funds?) (?:in|received|came in|came into|went into)|receive[ds]?|(?:came|come|went) into',
        'outgoing': r'outgoing|outbound|debits?|debited|money[ -]out|going out of|payment out of|funds? left|left my account|payments? out|withdrawals?|(?:i|we) (?:already )?(?:sent|paid)|made today',
    },
    'order': {
        'newest': r'latest|last(?! (?:calendar )?month)|newest|most recent(?:ly)?|recent first',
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
TOTAL = re.compile(r'\b(?:total|sum|add up|combined amount|how much (?:did|have) (?:i|we) (?:spen[dt]|pay|paid))\b')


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
    mentioned = mentioned_numbers(question)
    for field, value in list(spec.items()):
        if field in FILTER_WORDS and not supported(field, value):
            del spec[field]
        elif field in ('amount_min','amount_max','count') and value not in mentioned:
            del spec[field]
    for field in ('period', 'direction', 'status'):
        if field not in spec and field in type(plan).model_fields:
            choices = FILTER_WORDS[field] if field != 'status' else STATUSES[plan.record]
            stated = [value for value in choices if supported(field, value)]
            if len(stated) == 1:
                spec[field] = stated[0]
    if plan.record == 'bills':
        categories = [category for category, aliases in BILL_TYPES.items()
                      if re.search(r'\b(?:' + aliases + r')\b', words)]
        if len(categories) == 1 and not re.search(r'\b(?:except|exclude|without|not)\b', words):
            spec['bill_type'] = categories[0]
    if plan.record != 'tickets' and TOTAL.search(words):
        spec['total'] = 'period' in spec or not re.search(
            r'\b(?:during|since|between|fiscal|last year|this year|from the past)\b', words)
    if plan.record == 'transactions':
        from ..customer_answers import receipt_for_latest_transaction
        if receipt_for_latest_transaction(question):
            spec.update(order='newest', count=1)
    return spec


def structured_filters_requested(tool, question):
    """Decide whether an otherwise empty structured plan has bank-owned filters."""
    record = next((key for key, (name, _) in TOOLS.items() if name == tool), None)
    if record is None:
        return False
    schema = SCHEMAS[record]
    plan = schema(record=record, **dict.fromkeys(key for key in schema.model_fields if key != 'record'))
    return bool(supported_filters(plan, question))

def query(conn, owner, plan, question):
    spec = supported_filters(plan, question)
    unapplied = []
    if plan.record == 'tickets' and spec.get('fields') == 'amount':
        unapplied.append('fields')
        del spec['fields']
    if plan.record == 'transactions':
        source, ownership, date_key = 'transactions r JOIN accounts a ON a.id=r.account_id', 'a.owner_id', 'r.date'
    elif plan.record == 'bills':
        source, ownership, date_key = 'bills r', 'r.owner_id', 'r.due_date'
    else:
        source, ownership, date_key = 'support_tickets r', 'r.owner_id', 'r.created_at'
    clauses, values = [ownership + '=?'], [owner]
    today = datetime.fromisoformat(business_day(datetime.now(timezone.utc).isoformat())).date()
    if status := spec.get('status'):
        if status == 'overdue':
            clauses.extend(("r.status='UNPAID'", 'r.due_date<?'))
            values.append(today.isoformat())
        else:
            clauses.append('r.status=?')
            values.append(status.upper())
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
        lo, hi = date_range(period, today)
        if plan.record == 'bills' and spec.get('status') == 'paid':
            date_key = 'r.paid_at'
        clauses.append(f'substr({date_key},1,10) BETWEEN ? AND ?')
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
    items = conn.execute(f'SELECT r.id,r.status,{date_key} AS date{amount_column} {where} ORDER BY {order_by},r.id LIMIT ?',
                         (*values, spec.get('count', 5))).fetchall()
    result = {'items': [dict(row) for row in items], 'record_filter': {'record': plan.record, 'applied': spec, 'unapplied': unapplied}}
    if spec.get('total'):
        count, total = conn.execute(f'SELECT COUNT(*),COALESCE(SUM(r.amount_vnd),0) {where}', values).fetchone()
        result.update(total_vnd=total, matching_records=count)
    return result


def render(conn, run, plan, vault, *, unfiltered=False):
    from .customer_records import amount, date, identifier
    tool, screen = TOOLS[plan.record]
    row = conn.execute("""SELECT result_json FROM agent_calls WHERE run_id=? AND name=?
                       AND decision='ALLOW' AND reason='AUTHORIZED' ORDER BY ordinal DESC LIMIT 1""",
                       (run['id'], tool)).fetchone()
    result = json.loads(row[0]) if row else {}
    observed = result.get('record_filter')
    if not isinstance(observed, dict) or observed.get('record') != plan.record:
        return f'I could not verify your {plan.record}. Open {screen} to check.'
    applied = observed['applied']
    labels = ', '.join(f'{key.replace("_", " ")} = {value}' for key, value in applied.items() if key != 'total')
    lines = [f'Your {plan.record}.' + (f' Filter: {labels}.' if labels else '')]
    if unfiltered and not applied:
        lines.append('No filter was applied.')
    if observed['unapplied']:
        lines.append('Not applied: ' + ', '.join(observed['unapplied']) + '.')
    if applied.get('total') and type(result.get('total_vnd')) is int and type(result.get('matching_records')) is int:
        lines.append(f"Total across {result['matching_records']} matching records: {amount(result['total_vnd'])}.")
    elif 'total' in applied:
        lines.append('I could not compute a total for the requested period.')
    for item in result['items']:
        key = identifier(vault.restore(str(item['id'])), r'(?:BILL|TX|TKT|TICKET|INVOICE)')
        values = {'date': date(item['date']), 'amount': amount(item.get('amount_vnd')),
                  'status': item['status'] if str(item['status']).lower() in STATUSES[plan.record] else ''}
        parts = [key, *([values[applied['fields']]] if applied.get('fields') else values.values())]
        lines.append(' · '.join(v for v in parts if v) or 'Matching record.')
    if not result['items']:
        lines.append('No matching records were returned.')
    return '\n'.join(lines)
