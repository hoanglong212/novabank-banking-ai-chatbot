"""Validated customer projections for existing read tools."""
import json
import re
from calendar import month_name
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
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
        'unpaid': r'unpaid|outstanding|not (?:yet )?paid|still owe|owe|still need paying|remaining (?:balance|amount)',
        'overdue': r'overdue|past[ -](?:their |the )?due(?: date)?|late|missed (?:their |the )?(?:deadline|due date)',
        'open': r'(?<!i )(?<!we )(?<!to )open|awaiting (?:a )?(?:reply|response|answer)|still need (?:a |an )?(?:reply|response|answer)',
        'in_progress': r'in progress|being worked on|under review',
        'resolved': r'resolved',
        'closed': r'closed',
    },
    'direction': {
        'incoming': r'incoming|inbound|credits?(?! card)|credited|deposits? (?:arrived|credited|from|over)|(?:salary|payroll) (?:hit|arrived|posted)|(?:money|funds?) (?:in|received|came in|came into|went into)|receive[ds]?|(?:came|come|went) into',
        'outgoing': r'outgoing|outbound|debits?|debited|money[ -]out|going out of|payment out of|funds? left|left my account|payments? out|withdrawals?|(?:i|we) (?:already )?(?:sent|paid)|did (?:i|we) (?:send|pay|make)|(?:i|we) made|(?:sent|paid) (?:out|to)',
    },
    'order': {
        'newest': r'latest|newest|most recent(?:ly)?|recent first|last(?= (?:[\w-]+ )?(?:transactions?|transfers?|payments?|entries|receipts?|tickets?|purchases?))',
        'oldest': r'earliest(?![ -](?:due|deadlines?))|oldest|first(?= (?:[\w-]+ )?(?:movements?|entries|transfers?|transactions?|cases?))|came first',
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
                   r"how much)\b")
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



_WEEK = re.compile(r'\b(?:last|previous|prior) (?:calendar )?week\b')
_NEXT_MONTH = re.compile(r'\s+(?:and|or)\s+(?:(?:in|during|for) )?(' + '|'.join(MONTHS) + r')(?:\s+(\d{4}))?\b')
_NEXT_WEEKDAY = re.compile(r'\s+(?:and|or)\s+(?:on )?(' + '|'.join(WEEKDAYS) + r')\b')


def _calendar_periods(words, today):
    monday = today - timedelta(days=today.weekday())
    for match in _WEEK.finditer(words):
        yield match, 'last week', monday - timedelta(days=7), monday - timedelta(days=1)
    for match in PAST_WINDOW.finditer(words):
        amount, unit = match.groups()
        if not (amount.isdecimal() or NUMBER_WORDS.fullmatch(amount)):
            continue
        numbers = mentioned_numbers(amount)
        if len(numbers) != 1:
            continue
        number = numbers.pop()
        if unit.startswith('day') and 1 <= number <= 3660:
            yield match, f'last {number} days', today - timedelta(days=number-1), today
        elif unit.startswith('month') and 1 <= number <= 120:
            month = today.year * 12 + today.month - number
            yield match, f'last {number} months', today.replace(year=(month-1)//12, month=(month-1)%12+1, day=1), today
    for pattern, continuation in ((NAMED_PERIOD, _NEXT_MONTH), (WEEKDAY, _NEXT_WEEKDAY)):
        for initial in pattern.finditer(words):
            following = continuation.match(words, initial.end())
            for match in (initial, following):
                if match is None:
                    continue
                name = match[1]
                if name in MONTHS:
                    month = MONTHS[name]
                    year = int(match[2]) if match[2] else today.year - int(month > today.month)
                    if 1900 <= year <= 9998:
                        start = today.replace(year=year, month=month, day=1)
                        following_month = start.replace(month=month+1) if month < 12 else start.replace(year=year+1, month=1)
                        yield match, f'{month_name[month]} {year}', start, following_month - timedelta(days=1)
                else:
                    weekday = WEEKDAYS.index(name)
                    day = today - timedelta(days=(today.weekday()-weekday) % 7)
                    if initial[0].startswith('last ') and day >= monday:
                        day -= timedelta(days=7)
                    elif initial[0].startswith('this '):
                        day = monday + timedelta(days=weekday)
                    yield match, name, day, day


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



# These words describe the request or its record set, without restricting rows.
_NEUTRAL = set(('how much many did do does have has i we my our me please can could would you show list '
                'give tell pull up look find what which is was were are there the a an of for on in during from over by to at '
                'as with that those these them and both all each any vnd dong amount value number count '
                'results records entries movements items made make posted money').split())
_RECORD_NOUNS = {
    'transactions': r'transactions?|payments?|entries|activity|history|receipts?|bank|accounts?',
    'bills': r'bills?|invoices?|ones',
    'card_purchases': r'cards?|purchases?|charges?|transactions?|activity',
    'tickets': r'tickets?|support|cases?|help|requests?',
}
_NEGATED = re.compile(r'\b(?:not(?! only)|without|except|omit|exclude|excluding|leave out|leaving out)'
                      r'(?: (?:the|my|any|all|those|these|already|yet|been|paying))* $')
_WORD = re.compile(r'[^\W_]+')
_ORDERED_COUNT = re.compile(r'\b(?:first|last|latest|earliest|newest|oldest|top)\s+(\d+|' + '|'.join(SMALL)
                            + r')\s+(?=(?:\w+\s+)?(?:transactions?|transfers?|payments?|entries|'
                              r'receipts?|bills?|tickets?|purchases?|charges?|results|records)\b)')
_DISPLAY_COUNT = re.compile(r'\b(?:show|list|give me|which)\s+(?:(?:me|the) )?(\d+|' + '|'.join(SMALL)
                            + r')\b(?!\s+(?:days?|months?|weeks?|vnd|dong)\b)')
_ONE = re.compile(r'\b(?:the|my) (?:single |top |biggest |largest |smallest |latest |newest |oldest |most recent |last |first )+'
                  r'(?:\w+ )?(?:transaction|transfer|payment|bill|purchase|charge|receipt|ticket)\b')
_SPENDING = r'(?:i|we) (?:did |have )?spen[dt]|(?:my|our) spending'
_EXCEPT_OVERDUE = re.compile(r'\b(?:except|excluding|without) (?:the )?(?:overdue|past.due)(?: ones)?\b')
_CARD_TYPES = re.compile(r'\b(debit|credit)(?= (?:and|or) (?:my )?(?:debit|credit) cards?\b| cards?\b)')


@dataclass
class FilterEvidence:
    spec: dict
    periods: list[tuple[date, date]]
    missing: list[str]
    preview_count: bool


def _filter_evidence(plan, question):
    words = question.casefold().replace('’', "'")
    record = plan.record
    spec, covered, missing = {}, [], []

    def matches(pattern):
        return [m for m in re.finditer(r'\b(?:' + pattern + r')\b', words)
                if not _NEGATED.search(words[:m.start()])]

    def cover(found):
        covered.extend(m.span() for m in found)

    def choose(field, supported):
        evidence = {value: found for value, pattern in supported.items() if (found := matches(pattern))}
        if len(evidence) == 1:
            value, found = next(iter(evidence.items()))
            spec[field] = value
            cover(found)
        elif evidence:
            missing.append(f'more than one {field} requested')

    totals = list(TOTAL.finditer(words))
    counts = list(COUNT.finditer(words))
    total, count = bool(totals), bool(counts)
    figure = count or total
    if len(totals) + len(counts) > 1:
        missing.append('separate figures requested')
    if count:
        spec['aggregate_count'] = True
    elif total:
        spec['total'] = True
        if record == 'tickets':
            missing.append('a monetary amount for tickets')
    cover(totals + counts)

    for field in ('direction', 'status', 'order', 'fields'):
        if field not in type(plan).model_fields:
            continue
        options = FILTER_WORDS[field]
        if field == 'status':
            options = {key: options[key] for key in STATUSES[record]}
            if record == 'bills':
                options['unpaid'] += r'|amount (?:still )?due|balance (?:still )?due'
        elif field == 'direction':
            options = {**options, 'outgoing': options['outgoing'] + '|' + _SPENDING}
        elif field == 'order':
            allowed = {'tickets': {'newest', 'oldest'}, 'bills': options.keys()}.get(
                record, {'newest', 'oldest', 'largest', 'smallest'})
            options = {key: pattern for key, pattern in options.items() if key in allowed}
        # Legacy broad status-display pattern can span unrelated terms. Do not use
        # it as evidence that restrictions in an aggregate were applied.
        elif field == 'fields' and figure:
            continue
        choose(field, options)

    if record == 'tickets' and spec.get('fields') == 'amount':
        del spec['fields']
        missing.append('fields')
    if record == 'bills' and spec.get('status') == 'unpaid':
        if exclusion := _EXCEPT_OVERDUE.search(words):
            cover([exclusion])
            spec['exclude'] = 'overdue bills'

    preview_count = False
    ordered_one = re.search(r'\b(?:the|my) (?:\w+ ){1,3}(one)(?= of\b)', words)
    if requested := next(iter(_ORDERED_COUNT.finditer(words)), None) or _DISPLAY_COUNT.search(words):
        number = next(iter(mentioned_numbers(requested[1])), 0)
        if 1 <= number <= 50:
            spec['count'] = number
            cover([requested])
            preview_count = bool(figure and _DISPLAY_COUNT.fullmatch(requested[0])
                                 and re.search(r'[.!?;]\s*$', words[:requested.start()]))
            if requested[0].startswith(('first ', 'earliest ', 'oldest ')):
                spec.setdefault('order', 'oldest')
            elif requested[0].startswith(('last ', 'latest ', 'newest ')):
                spec.setdefault('order', 'newest')
            elif requested[0].startswith('top '):
                spec.setdefault('order', 'largest')
    elif ordered_one and spec.get('order'):
        spec['count'] = 1
        covered.append(ordered_one.span(1))
    elif _ONE.search(words) and (spec.get('order') or matches('single')):
        spec['count'] = 1
        cover(matches('single'))

    if record != 'tickets':
        bounds = {'amount_min': [], 'amount_max': []}
        for match in MONEY_BOUND.finditer(words):
            minor, digits = match.groups()
            number = int(digits.replace(',', ''))
            if 0 <= number <= 10**15 and not _NEGATED.search(words[:match.start()]):
                if minor in {'at least', 'no less than', 'over', 'above', 'more than'} or minor.startswith('exceed'):
                    bounds['amount_min'].append((number + (minor not in {'at least', 'no less than'}), match))
                else:
                    bounds['amount_max'].append((number - (minor not in {'at most', 'no more than'}), match))
        for key, relevant in bounds.items():
            if len(relevant) == 1:
                spec[key] = relevant[0][0]
                cover([relevant[0][1]])
            elif relevant:
                missing.append('more than one amount bound requested')

    today = bank_day()
    periods = [(m, name, *date_range(name, today)) for name, pattern in FILTER_WORDS['period'].items()
               for m in matches(pattern)]
    periods.extend(edge for edge in _calendar_periods(words, today) if not _NEGATED.search(words[:edge[0].start()]))
    # Longest overlapping phrase wins (for example, "last Saturday and Sunday").
    chosen = []
    for edge in sorted(periods, key=lambda edge: (edge[0].start(), -len(edge[0][0]))):
        if not chosen or edge[0].start() >= chosen[-1][0].end():
            chosen.append(edge)
    if chosen:
        labels = list(dict.fromkeys(name for _, name, _, _ in chosen))
        spec['period'] = ' and '.join(labels)
        cover([m for m, _, _, _ in chosen])
        for left, right in zip(chosen, chosen[1:]):
            if re.fullmatch(r'\s+(?:or|and)\s+(?:(?:in|on|during)\s+)?', words[left[0].end():right[0].start()]):
                covered.append((left[0].end(), right[0].start()))

    if record == 'bills':
        found = {name: hits for name, alias in BILL_TYPES.items() if (hits := matches(alias))}
        if found:
            spec['bill_type'] = ' and '.join(found)
            for hits in found.values():
                cover(hits)
            if spec.get('status') == 'paid':
                cover(matches('pay for'))
    if record in ('transactions', 'card_purchases'):
        if party := named_counterparty(question):
            if fetch := re.search(r'\b(?:at|with|from|to)\s+(?:(?:my |the )?(?:saved )?(?:payee|recipient)\s+)?'
                                  r'["“]?' + re.escape(party.casefold()) + r'["”]?(?=\W|$)', words):
                if not _NEGATED.search(words[:fetch.start()]):
                    spec['merchant or payee'] = party
                    cover([fetch])
    if record == 'card_purchases':
        kinds = {m[1] for m in _CARD_TYPES.finditer(words) if not _NEGATED.search(words[:m.start()])}
        spec['type'] = ' and '.join(sorted(kinds)) + ' card purchases' if kinds else 'card purchases'
        for kind in kinds:
            cover(matches(kind + r'(?= (?:and|or) (?:my )?(?:debit|credit) cards?\b| cards?\b)'))
        spending = matches(_SPENDING)
        cover(spending)
        if figure and not spending and not matches('purchases?'):
            missing.append('card activity other than purchases')
    if record == 'transactions' and (transfers := matches(r'transfers?|(?:i|we) (?:did |have )?sen[dt]')):
        found = {label: hits for label, alias in TRANSFER_TYPES.items() if (hits := matches(alias))}
        spec['type'] = ' and '.join(found) or 'transfers'
        cover(transfers)
        for hits in found.values():
            cover(hits)

    if record in ('bills', 'transactions') and not figure:
        from ..customer_answers import receipt_for_latest_transaction
        if receipt_for_latest_transaction(question):
            spec.update(order='newest', count=1)
            if record == 'bills':
                spec['status'] = 'paid'

    leftover = [m[0] for m in _WORD.finditer(words)
                if m[0] not in _NEUTRAL and not re.fullmatch(_RECORD_NOUNS[record], m[0])
                and not any(lo <= m.start() and m.end() <= hi for lo, hi in covered)]
    if leftover:
        if {'between', 'compare', 'compared', 'versus', 'minus', 'difference'} & set(leftover):
            missing.append('comparison with another period or amount')
        elif {'except', 'excluding', 'exclude', 'without', 'omit'} & set(leftover):
            missing.append('exclusion requested')
        elif re.search(r'\b(?:spend|spent|spending) on\b', words) and record in ('transactions', 'card_purchases'):
            missing.append('the spending category or card qualifier')
        elif re.search(r'\b(?:at|for|with)\b', words):
            missing.append('the requested merchant, recipient or category')
        else:
            missing.append('part of the requested scope')
    return FilterEvidence(spec, [(lo, hi) for _, _, lo, hi in chosen], missing, preview_count)


def supported_filters(plan, question):
    # The same evidence drives planning and the owned query.
    return {key: value for key, value in _filter_evidence(plan, question).spec.items() if key != 'exclude'}


def card_purchase_question(question):
    from .customer_read import CARD_ACTIVITY
    from .disclosure import financial_classes

    return bool(CARD_ACTIVITY.search(question.casefold()) and
                'card_available' not in financial_classes({'text': question}))


def _requested_scope(question):
    return re.search(r'\b(?:except|without|excluding|compare|between|(?:spent|spend) on)\b|'
                     r'\b(?:transactions?|purchases?|payments?|bills?|tickets?) (?:for|from|at|with|in|during|since|on)\b',
                     question.casefold())


def structured_filters_requested(tool, question):
    """Decide whether an otherwise empty structured plan has bank-owned filters."""
    record = next((key for key, (name, _) in TOOLS.items() if name == tool), None)
    if record is None:
        return False
    if record == 'card_purchases' and not card_purchase_question(question):
        return False
    schema = SCHEMAS[record]
    plan = schema(record=record, **dict.fromkeys(key for key in schema.model_fields if key != 'record'))
    evidence = _filter_evidence(plan, question)
    return bool(evidence.spec or (evidence.missing and _requested_scope(question)))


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
            'period' in requested and requested['period'] not in FILTER_WORDS['period']) or (
            _filter_evidence(plan, question).missing):
        return plan.model_dump()
    return None


def query(conn, owner, plan, question):
    evidence = _filter_evidence(plan, question)
    spec, unapplied = evidence.spec, evidence.missing
    today = bank_day()
    if unapplied and (spec.get('total') or spec.get('aggregate_count')):
        return {'items': [], 'record_filter': {'record': plan.record, 'applied': spec, 'unapplied': unapplied}}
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
        kinds = {kind.upper() for kind in ('credit', 'debit') if kind in spec['type'].split()}
        if len(kinds) == 1:
            clauses.append('c.kind=?')
            values.append(kinds.pop())
    elif plan.record == 'transactions' and (transfer_type := spec.get('type')):
        kind = {'internal transfers': 1, 'external transfers': 0}.get(transfer_type)
        type_check = ' AND t.internal=?' if kind is not None else ''
        clauses.append('''EXISTS (SELECT 1 FROM transfers t
            WHERE ((t.transaction_id=r.id AND t.from_account=r.account_id)
            OR EXISTS (SELECT 1 FROM transaction_details d WHERE d.transaction_id=r.id AND d.transfer_id=t.id))
            ''' + type_check + ')')
        if kind is not None:
            values.append(kind)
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
    if spec.get('exclude'):
        clauses.append('r.due_date>=?')
        values.append(today.isoformat())
    if direction := spec.get('direction'):
        clauses.append('r.direction=?')
        values.append({'incoming': 'in', 'outgoing': 'out'}[direction])
    if category := spec.get('bill_type'):
        categories = category.split(' and ')
        clauses.append('r.category IN (' + ','.join('?' for _ in categories) + ')')
        values.extend(categories)
    for key, op in (('amount_min', '>='), ('amount_max', '<=')):
        if key in spec:
            clauses.append('r.amount_vnd' + op + '?')
            values.append(spec[key])
    if evidence.periods:
        dated_at = plan.record in ('tickets', 'card_purchases') or date_key == 'r.paid_at'
        date_expr = f"date({date_key},'+7 hours')" if dated_at else date_key
        clauses.append('(' + ' OR '.join(f'{date_expr} BETWEEN ? AND ?' for _ in evidence.periods) + ')')
        values.extend(day.isoformat() for period in evidence.periods for day in period)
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
    if spec.get('total') or spec.get('aggregate_count'):
        amount_field = 'r.amount_vnd' if spec.get('total') else '1'
        scope = f'SELECT {amount_field} AS amount {where}'
        if 'count' in spec and not evidence.preview_count:
            scope += f' ORDER BY {order_by},r.id LIMIT ?'
            values.append(spec['count'])
        count, total = conn.execute(f'SELECT COUNT(*),COALESCE(SUM(amount),0) FROM ({scope})', values).fetchone()
        result['matching_records'] = count
        if spec.get('total'):
            result['total_vnd'] = total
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
        lines.append(f'Check {screen} for the full result.')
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
