"""Validated customer projections for existing read tools."""
import json
import re
from calendar import month_abbr, month_name
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..posting import business_day


TOOLS = {'transactions': ('get_recent_transactions', 'Activity'), 'tickets': ('get_support_tickets', 'Explore, Help & support'),
         'bills': ('get_bills', 'Explore, Pay bills'), 'card_purchases': ('get_cards', 'Explore, Cards')}
STATUSES = {'transactions': ('pending', 'completed', 'failed'),
            'bills': ('paid', 'unpaid', 'overdue'), 'tickets': ('open', 'in_progress', 'resolved', 'closed'),
            'card_purchases': ('completed', 'pending', 'failed')}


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
    status: Literal['completed', 'pending', 'failed'] | None = None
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
        'completed': r'completed|settled|posted|finished processing|cleared successfully|processed successfully|went through',
        'failed': r'fail(?:ed)?|unsuccessful|rejected|did not complete',
        'paid': r'paid|settled|cleared|did (?:i|we)(?: already)? pay',
        'unpaid': r'unpaid|outstanding|not (?:yet )?paid|still owe|owe|still need paying|remaining (?:balance|amount)',
        'overdue': r'overdue|past[ -](?:their |the )?due(?: date)?|late|missed (?:their |the )?(?:deadline|due date)',
        'open': r'(?<!i )(?<!we )(?<!to )open|awaiting (?:a )?(?:reply|response|answer)|still need (?:a |an )?(?:reply|response|answer)',
        'in_progress': r'in progress|being worked on|under review',
        'resolved': r'resolved',
        'closed': r'closed',
    },
    'direction': {
        'incoming': r'came in|incoming|inbound|credits?(?! card)|credited|deposits? (?:arrived|credited|from|over)|(?:salary|payroll) (?:hit|arrived|posted)|(?:money|funds?) (?:in|received|came in|came into|went into)|receive[ds]?|(?:came|come|went) into',
        'outgoing': r'(?:i|we) (?:transferred|moved)|outgoing|outbound|debits?|debited|money[ -]out|(?:money|funds?) went out|(?:going|went) out of (?:my |our |the )?accounts?|going out of|(?:sent|transferred|paid|moved) out|payment out of|funds? left|left my account|payments? out|withdrawals?|(?:i|we) (?:already )?(?:sent|paid)|did (?:i|we) (?:send|pay|make)|(?:i|we) made|(?:sent|paid) (?:out|to)',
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
COUNT = re.compile(r'\b(?:how many(?: times)?|count(?: of)?|number of)\b')
WEEKDAYS = tuple('monday tuesday wednesday thursday friday saturday sunday'.split())
MONTHS = {name.lower(): i for names in (month_name, month_abbr) for i, name in enumerate(names) if i}
PAST_WINDOW = re.compile(r'\b(?:last|past|prior|previous|preceding) ([\w -]{1,34}?) (days?|weeks?|months?)\b')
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
_CURRENCY_NUMBER = r'(?:\d{1,3}(?:,\d{3})+|\d{1,16})'
_MONEY_RANGE = re.compile(r'\b(?:between|from)\s+(' + _CURRENCY_NUMBER + r')\s*(?:vnd|dong)?\s+'
                          r'(?:and|to|through)\s+(' + _CURRENCY_NUMBER + r')\s*(?:vnd|dong)\b')
_EXCLUDED_STATE = re.compile(r'\b(?:except(?: for)?|excluding|omit(?:ting)?|without|leav(?:e|ing) out)\s+'
                             r'(?:(?:the|those|ones|that|are|still|marked|any|already)\s+)*'
                             r'(pending|failed|completed|paid|unpaid|closed|open|resolved)\b'
                             r'(?:\s+(transfers?|transactions?|bills?|invoices?|cases?|tickets?|purchases?|ones))?')




_WEEK = re.compile(r'\b(?:last|previous|prior) (?:calendar )?week\b')
_NEXT_MONTH = re.compile(r'\s+(?:and|or)\s+(?:(?:in|during|for) )?(' + '|'.join(MONTHS) + r')(?:\s+(\d{4}))?\b')
_NEXT_WEEKDAY = re.compile(r'\s+(?:and|or)\s+(?:on )?(' + '|'.join(WEEKDAYS) + r')\b')


def _calendar_periods(words, today):
    monday = today - timedelta(days=today.weekday())
    for match in re.finditer(r'\b(this|current|last|previous|prior) (?:calendar )?(year|quarter)\b', words):
        previous = match[1] in ('last', 'previous', 'prior')
        if match[2] == 'year':
            start = date(today.year - previous, 1, 1)
            end = date(start.year, 12, 31) if previous else today
        else:
            start = date(today.year, 1 + 3 * ((today.month - 1) // 3), 1)
            end = start - timedelta(days=1) if previous else today
            if previous:
                start = end.replace(month=end.month - 2, day=1)
        yield match, match[0], start, end
    for match in re.finditer(r'\b\d{4}-\d{2}-\d{2}\b', words):
        try:
            day = date.fromisoformat(match[0])
        except ValueError:
            continue
        yield match, match[0], day, day
    for match in re.finditer(r'\b(?:on |in |from )?(' + '|'.join(MONTHS)
                             + r') (\d{1,2})(?:st|nd|rd|th)?(?:,? (\d{4}))?\b', words):
        month = MONTHS[match[1]]
        try:
            day = date(int(match[3]) if match[3] else today.year - (month > today.month), month, int(match[2]))
        except ValueError:
            continue
        yield match, match[0], day, day
    for match in re.finditer(r'\b(?:the )?day before yesterday\b', words):
        day = today - timedelta(days=2)
        yield match, match[0], day, day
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
        elif unit.startswith('week') and 1 <= number <= 520:
            yield match, f'last {number} weeks', today - timedelta(weeks=number) + timedelta(days=1), today
        elif unit.startswith('month') and 1 <= number <= 120:
            month = today.year * 12 + today.month - number
            yield match, f'last {number} months', today.replace(year=(month-1)//12, month=(month-1)%12+1, day=1), today
    for match in re.finditer(r'\b(\d{1,3}|' + '|'.join(SMALL) + r') (days?|weeks?) ago\b', words):
        n = next(iter(mentioned_numbers(match[1])), 0)
        day = today - timedelta(days=n * (7 if match[2].startswith('week') else 1))
        yield match, match[0], day, day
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


def mask_record_values(question):
    """The bank retains the original predicates. The model needs only their kinds."""
    text = ''.join(ch.lower() if len(ch.lower()) == 1 else ch for ch in question)
    spans = [(m.start(), m.end(), '[date]') for m, _, _, _ in _calendar_periods(text, bank_day())
             if any(ch.isdigit() for ch in m[0])]
    spans.extend((m.start(), m.end(), '[amount condition]') for pattern in (MONEY_BOUND, _MONEY_RANGE)
                 for m in pattern.finditer(text))
    # Apply the longest overlap once without changing offsets in the original.
    cursor = 0
    parts = []
    for lo, hi, placeholder in sorted(spans, key=lambda item: (item[0], -item[1])):
        if lo >= cursor:
            parts.extend((question[cursor:lo], placeholder))
            cursor = hi
    return ''.join(parts) + question[cursor:]


def named_counterparty(question):
    # Treat named merchants and recipients as search text, never as a transfer destination or SQL.
    boundary = r'(?i:in|on|during|over|for|last|this|today|yesterday|tomorrow|before|after|since|between)'
    match = re.search(r'\b(?:at|with|from|to)\s+(?:my saved payee\s+)?'
                      rf'(["“][^"”]{{2,60}}["”]|[A-Z][\w&-]+(?:\s+(?!{boundary}\b)[A-Z][\w&-]+){{0,4}})'
                      rf'(?=\s+{boundary}\b|[?.!]|$)', question)
    if match:
        name = match[1].strip('"“”')
        if name.casefold() not in {'novabank', 'vnd'} and name.casefold() not in MONTHS and name.casefold() not in WEEKDAYS:
            return name
    entered = re.search(
        r'\b(?:at|with|(?:to|from) (?:my |the )?(?:payee|recipient))\s+'
        r'((?!(?:my|the|a|an|your|a debit|debit|credit|least|most)\b)[\w&-]+(?: [\w&-]+){0,4}?)'
        rf'(?=\s+{boundary}\b|[?.!]|$)', question, re.I)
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
_ACTOR_TRANSFER = (r'(?:(?:did|have|had) (?:i|we)|(?:i|we)(?: have| had| did|\'ve|\'d)?) '
                   r'(?:already |just |ever )?(?:transfer(?:red)?|sen[dt]|move[d]?|wire[d]?)')
_PASSIVE_RECEIPT = r'(?:(?:was i|were we)|(?:i was|we were)) (?:sent|wired|transferred)'
_SPENDING = r'(?:i|we) (?:did |have )?spen[dt]|(?:(?:my|our) )?(?:spending|expenses?|purchases?)'
_EXCEPT_OVERDUE = re.compile(r'\b(?:except|excluding|without) (?:the )?(?:overdue|past.due)(?: ones)?\b')
_CARD_TYPES = re.compile(r'\b(debit|credit)(?= (?:and|or) (?:my )?(?:debit|credit) cards?\b| cards?\b)')


@dataclass
class FilterEvidence:
    spec: dict
    periods: list[tuple[date, date]]
    missing: list[str]
    preview_count: bool
    spans: list[tuple[int, int]]


# Matrix clauses such as "I was wondering whether you could tell me ..." take
# the question as their object. Mask just the introduction in the original
# text, before aggregate cues are masked; leave all words of the question.
_INQUIRY = re.compile(
    r"(?:^|(?<=[.!?;,]))\s*(?:i(?:'m| am| was)?\s*(?:wondering|wonder|would like to know|wanted to know)"
    r"(?:\s+(?:if|whether)\s+you\s+(?:can|could|would)\s+(?:tell|show|give)\s+me)?"
    r"|(?:would|do) you mind (?:checking|telling me|showing me))\s+"
    r"(?=(?:how (?:much|many)|what|which|when|whether|the (?:sum|total|count))\b)")
# A self-contained purpose aside describes the customer, with no room for
# additional qualifiers ("for my notes about groceries" must remain in scope).
_BOOKKEEPING_ASIDE = re.compile(
    r"(?:^|(?<=[.!?;,]))\s*(?:for (?:my|our) (?:notes|records|bookkeeping)"
    r"|(?:i(?:'m| am)|we(?:'re| are)) (?:doing|balancing) (?:my|our|the) books)\s*(?=[,.!?;])")


def _unapplied_conditions(words, record, covered, figure):
    missing = []
    # Remove only spans with actual query evidence. A list warns on restrictions
    # (arguments of prepositions/operators or modifiers of a record noun).
    # Aggregates also fail closed on unclassified content in the record clause.
    masked = list(words)
    introductions = (m.span() for pattern in (_INQUIRY, _BOOKKEEPING_ASIDE) for m in pattern.finditer(words))
    for lo, hi in [*covered, *introductions]:
        masked[lo:hi] = ' ' * (hi - lo)
    # Find the syntactic attachment before hiding matched transfer/bill nouns.
    # Analyze only the residual words after the relative pronoun.
    nouns = _RECORD_NOUNS[record]
    heads = nouns + (r'|transfers?|debits?|credits?' if record == 'transactions' else '')
    for found in re.finditer(r'\b(?:' + heads + r')\s+((?:that|which|whose|where)\s+[^.!?;,]+)', words):
        start, end = found.span(1)
        residual_words = ''.join(masked[start:end])
        if any(m[0] not in _NEUTRAL and m[0] not in ('which', 'whose', 'where')
               for m in _WORD.finditer(residual_words)):
            missing.append(' '.join(residual_words.split()))
            masked[start:end] = ' ' * (end - start)
    residual = ''.join(masked)
    residual = re.sub(r'\b(?:where|whose|that|with)\s+(?=$|[?!.;])', ' ', residual)
    clauses = re.split(r'[!?;]+|(?<!\d)\.|\.(?!\d)', residual)
    for clause in clauses:
        clause = re.sub(r"\b(?:what|who|it|that|there)'s\b", ' ', clause)
        # Modal / infinitive wrappers express a request to inspect records.
        # Strip the wrapper but leave its object (including any qualifiers).
        clause = re.sub(r"^\s*(?:i(?:'m| am| was) (?:trying|hoping|looking) to|"
                        r"i (?:want|need|would like) to)\s+(?:check|see|find|review|know)\b", ' ', clause)
        clause = re.sub(r"\bi'm\b", ' ', clause)
        # Discourse before an independent request does not select records.
        clause = re.sub(r'^\s*(?:please\s+)?(?:can|could|would) you\s+(?:kindly\s+)?', '', clause)
        clause = re.sub(r'^\s*(?:i (?:want|need|would like) (?:to (?:see|know|check) )?|please )', '', clause)
        clause = re.sub(r'\b(?:right now|so far|by now)\b', '', clause)
        nouns = _RECORD_NOUNS[record]
        tokens = [m for m in _WORD.finditer(clause)
                  if m[0] not in _NEUTRAL and not re.fullmatch(nouns, m[0])]
        if not tokens:
            continue
        # Prefer a contiguous unsupported noun phrase over the surrounding
        # request. A matched bank field is a boundary, even after masking.
        predicate = re.search(r'\b(?:except|excluding|without|omit|exclude|not|between|compared?|versus|minus|difference|'
                              r'since|before|after|under|above|below|over|by|from|to|at|on|with|for|in|where|whose|tagged|marked|labeled|labelled|matching)\s+\S', clause)
        modifier = re.search(r'\b[\w-]+\s+(?:' + nouns + r')\b', clause)
        if not (figure or predicate or modifier or re.search(r'\b(?:refunds?|qr)\b', clause)):
            continue
        if not figure and not any(
                (predicate and m.end() > predicate.start()) or
                (modifier and modifier.start() <= m.start() < modifier.end()) or m[0] in ('qr', 'refund', 'refunds')
                for m in tokens):
            continue
        if re.search(r'\b(?:except|excluding|without|omit|exclude)\b', clause):
            missing.append('exclusion requested')
        if not figure:
            if predicate:
                tokens = [m for m in tokens if m.end() > predicate.end() - 1
                          or m.start() >= predicate.start() and m[0] in ('except', 'without', 'excluding')] or tokens
            elif modifier:
                # Include adjacent modifiers ("coffee shop"), but exclude
                # words outside the noun phrase and unrelated trailing prose.
                last = next((i for i, m in enumerate(tokens)
                             if modifier.start() <= m.start() < modifier.end()), None)
                if last is not None:
                    first = last
                    while first and clause[tokens[first-1].end():tokens[first].start()] == ' ':
                        first -= 1
                    tokens = tokens[first:last+1]
        detail = ' '.join(m[0] for m in tokens)
        missing.append(detail)
    return missing


def calendar_windows(words, covered, missing):
    today = bank_day()
    periods = [(m, name, *date_range(name, today)) for name, pattern in FILTER_WORDS['period'].items()
               for m in re.finditer(r'\b(?:' + pattern + r')\b', words)
               if not _NEGATED.search(words[:m.start()])]
    periods.extend(edge for edge in _calendar_periods(words, today) if not _NEGATED.search(words[:edge[0].start()]))
    # Longest overlapping phrase wins (for example, "last Saturday and Sunday").
    chosen = []
    for edge in sorted(periods, key=lambda edge: (edge[0].start(), -len(edge[0][0]))):
        if not chosen or edge[0].start() >= chosen[-1][0].end():
            chosen.append(edge)
    if chosen:
        covered.extend((m.start(), m.end() + (2 if words[m.end():].startswith("'s") else 0))
                       for m, _, _, _ in chosen)
        # Directional date bounds and inclusive ranges must be resolved before
        # treating several independently named periods as a union.
        ranges = []
        for match, label, lo, hi in chosen:
            prefix = words[:match.start()]
            if ranges:
                previous, prior_label, start, end = ranges[-1]
                connector = words[previous.end():match.start()].strip()
                between = re.search(r'\bbetween\s*$', words[:previous.start()])
                if connector in ('through', 'to', 'until') or connector == 'and' and between:
                    if start > hi:
                        missing.append(words[previous.start():match.end()])
                    covered.append((between.start() if between else previous.start(), match.end()))
                    ranges[-1] = (match, prior_label + ' through ' + label, start, hi)
                    continue
            if bound := re.search(r'\b(before|after|since|through|until)\s*$', prefix):
                operator = bound[1]
                covered.append(bound.span())
                if operator in ('before', 'until', 'through'):
                    hi = lo - timedelta(days=1) if operator == 'before' and lo > date.min else hi
                    lo = date.min
                else:
                    lo = hi + timedelta(days=1) if operator == 'after' and hi < date.max else lo
                    hi = date.max
                label = operator + ' ' + label
            ranges.append((match, label, lo, hi))
        chosen = ranges
        for left, right in zip(chosen, chosen[1:]):
            if re.fullmatch(r'\s+(?:or|and)\s+(?:(?:in|on|during)\s+)?', words[left[0].end():right[0].start()]):
                covered.append((left[0].end(), right[0].start()))
    return chosen


def _filter_evidence(plan, question):
    words = question.casefold().replace('’', "'")
    record = plan.record
    spec, covered, missing = {}, [], []

    original = words
    exclusions = [m for m in _EXCLUDED_STATE.finditer(words) if m[1] in STATUSES[record]]
    if len(exclusions) == 1:
        ex = exclusions[0]
        spec['excluded status'] = ex[1]
        if record == 'transactions' and (ex[2] or '').startswith('transfer'):
            spec['excluded type'] = 'transfers'
        words = words[:ex.start()] + ' ' * len(ex[0]) + words[ex.end():]
        covered.append(ex.span())

    def matches(pattern):
        return [m for m in re.finditer(r'\b(?:' + pattern + r')\b', words)
                if not _NEGATED.search(words[:m.start()])]

    def cover(found):
        for m in found:
            # Possessive suffixes on a matched noun or period carry no new predicate.
            end = m.end() + (2 if words[m.end():].startswith("'s") else 0)
            covered.append((m.start(), end))

    def choose(field, supported):
        evidence = {value: found for value, pattern in supported.items() if (found := matches(pattern))}
        # A longer phrase such as "not yet paid" or "unpaid" has priority
        # over a shorter positive cue entirely contained in it.
        evidence = {key: [m for m in hits if not any(
            other.start() <= m.start() and other.end() >= m.end() and other.span() != m.span()
            for k, others in evidence.items() if k != key for other in others)]
                    for key, hits in evidence.items()}
        evidence = {key: hits for key, hits in evidence.items() if hits}
        if len(evidence) == 1:
            value, found = next(iter(evidence.items()))
            spec[field] = value
            cover(found)
        elif evidence:
            missing.append(' / '.join(hits[0][0] for hits in evidence.values()))

    totals = list(TOTAL.finditer(words))
    counts = list(COUNT.finditer(words))
    total, count = bool(totals), bool(counts)
    figure = count or total
    # "How much ... in total" is a single amount; repeated questions or an
    # amount plus a count ask for separate figures.
    aggregate_kinds = [m[0] for m in totals]
    single_amount = len(totals) == 2 and 'how much' in aggregate_kinds and any(
        token.startswith('total') for token in aggregate_kinds
    ) and not re.search(r'\b(?:and|versus|minus|compared)\b|[;?!]', words[totals[0].end():totals[1].start()])
    if (total and count) or len(counts) > 1 or (len(totals) > 1 and not single_amount):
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
                options['paid'] += r'|(?:i|we) (?:last |already )?paid|(?:i|we) (?:last )?pay|(?:i|we) spen[dt] on'
                options['unpaid'] += r'|amount (?:still )?due|balance (?:still )?due|(?:remain(?:s|ed)?|(?:is|are|were) still) unpaid'
        elif field == 'direction':
            options = {**options, 'incoming': options['incoming'] + '|' + _PASSIVE_RECEIPT,
                       'outgoing': '|'.join((options['outgoing'], _SPENDING, _ACTOR_TRANSFER))}
        elif field == 'order':
            allowed = {'tickets': {'newest', 'oldest'}, 'bills': options.keys()}.get(
                record, {'newest', 'oldest', 'largest', 'smallest'})
            options = {key: pattern for key, pattern in options.items() if key in allowed}
        # Legacy broad status-display pattern can span unrelated terms. Do not use
        # it as evidence that restrictions in an aggregate were applied.
        elif field == 'fields' and figure:
            continue
        choose(field, options)

    if record == 'tickets':
        cover(matches(r'(?:contact(?:ed)?|reach(?:ed)? out to) support (?:via|through|using)'))
    if record == 'tickets' and (filing := matches(r'(?:did (?:i|we) (?:open|file|raise|create)|(?:i|we) (?:opened|filed|raised|created))')):
        cover(filing)
    if not figure and not spec.get('order') and (recent := matches(r'recent(?:ly)?')):
        spec['order'] = 'newest'
        cover(recent)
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
    elif spec.get('order') and (
            _ONE.search(words) or re.search(r'\b(?:latest|newest|earliest|oldest|most recent|first|last|largest|smallest)\s+'
                r'(?:one\b|(?:(?:completed|pending|failed|paid|unpaid|outgoing|incoming|card|bank|internal|external)\s+)*'
                r'(?:transfer|case|payment|ticket|purchase|bill|invoice|entry|transaction|debit|credit)\b)', words)):
        spec['count'] = 1
        cover(matches(r'(?:just )?(?:a )?single|(?:just )?one(?= (?:row|entry|record)\b)|one(?= of\b)'))
    elif _ONE.search(words) and matches('single'):
        spec['count'] = 1
        cover(matches('single'))

    if record != 'tickets':
        bounds = {'amount_min': [], 'amount_max': []}
        for match in _MONEY_RANGE.finditer(words):
            lo, hi = (int(v.replace(',', '')) for v in match.groups())
            if lo <= hi <= 10**15:
                bounds['amount_min'].append((lo, match))
                bounds['amount_max'].append((hi, match))
            else:
                missing.append('invalid amount range')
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

    chosen = calendar_windows(words, covered, missing)
    if chosen:
        spec['period'] = ' and '.join(dict.fromkeys(label for _, label, _, _ in chosen))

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
    if record == 'transactions':
        from ..insights import CATEGORIES
        category = matches(r'(?:in (?:the )?('+ '|'.join(CATEGORIES) + r') category|(?:spen[dt] on|categorized as) ('
                           + '|'.join(CATEGORIES) + r'))')
        if len(category) == 1:
            spec['category'] = next(value for value in category[0].groups() if value)
            cover(category)
    transfer_terms = [m for m in matches(r'transfers?|transferred|transferring|(?:i|we) (?:did |have )?(?:sen[dt]|moved?)')
                      if not any(lo <= m.start() and m.end() <= hi for lo, hi in covered)
                      or m[0].endswith(('sent', 'transferred', 'moved'))]
    if record == 'transactions' and (transfers := transfer_terms or matches(_ACTOR_TRANSFER + '|' + _PASSIVE_RECEIPT)
                                     or matches('|'.join(TRANSFER_TYPES.values()))):
        found = {label: hits for label, alias in TRANSFER_TYPES.items() if (hits := matches(alias))}
        spec['type'] = ' and '.join(found) or 'transfers'
        if re.search(r'\b(?:sent|moved|transferred) to\b', words):
            spec.setdefault('direction', 'outgoing')
        cover(transfers)
        for hits in found.values():
            cover(hits)

    if record == 'tickets':
        for role, actor in (('customer', 'i|customer|me'), ('staff', 'staff|support|agent')):
            replies = matches(r'(?:' + actor + r') (?:last replied|replied last)|(?:last|latest|most recent) (?:reply|response|message) (?:was |came )?from (?:the )?(?:' + actor + ')')
            if replies:
                if 'last reply' in spec:
                    missing.append('multiple last reply authors')
                spec['last reply'] = role
                cover(replies)
    if record == 'tickets' and 'last reply' not in spec:
        staff_reply = matches(r'(?:has |did )?(?:support|staff|an agent) (?:ever |already )?(?:replied|responded|reply|respond)')
        if staff_reply:
            spec['staff reply'] = True
            cover(staff_reply)
    if record == 'transactions' and (qr := matches(r'(?:viet)?qr(?:[ -]codes?)?')):
        spec['origin'] = 'qr'
        cover(qr)
    if record == 'transactions' and (refunds := matches('refunds?')):
        spec['refund'] = True
        cover(refunds)
    if record == 'bills':
        if ordered_paid := matches(r'(?:i|we) last (?:paid|settled|pay)|(?:last|latest|newest) (?:\w+ ){0,2}bill (?:that )?(?:i|we) paid'):
            spec.update(order='newest', count=1, status='paid')
            cover(matches(r'(?:i|we) last (?:paid|settled|pay)'))
        latest = matches(r'(?:last|latest|newest|most recent) (?:\w+ ){0,2}(?:bill|invoice)(?: (?:that )?i (?:paid|settled))?')
        if latest:
            spec.update(order='newest', count=1)
            cover(matches(r'last|latest|most recent|newest'))
            if matches('paid|settled'):
                spec['status'] = 'paid'
            # Leave any qualifier between the order and the record noun visible.
    if record in ('bills', 'transactions') and not figure:
        from ..customer_answers import receipt_for_latest_transaction
        if receipt_for_latest_transaction(question):
            spec.update(order='newest', count=1)
            if record == 'bills':
                spec['status'] = 'paid'

    # Recognize wrappers as units with a grammatical role, not as a global set
    # of neutral words. A dated 'before ...' still has its own range predicate.
    cover(matches(r'(?:can|could|may) (?:i|we) (?:see|view)|(?:show|let) (?:me|us) see'))
    cover(matches(r'from before(?=\s*[\s.!?]*$)'))
    if spec.get('direction') == 'outgoing':
        cover(matches(r'(?:sent|transferred|moved|paid) out'))
    if spec.get('count') == 1:
        cover(matches(r'(?:just |only )?(?:a )?single|(?:just |only )?one (?:row|entry|record)'))
    missing.extend(_unapplied_conditions(original, record, covered, figure))
    return FilterEvidence(spec, [(lo, hi) for _, _, lo, hi in chosen], missing, preview_count, sorted(set(covered)))


def supported_filters(plan, question):
    # The same evidence drives planning and the owned query.
    return {key: value for key, value in _filter_evidence(plan, question).spec.items() if key != 'exclude'}


def card_purchase_question(question):
    from .customer_read import CARD_ACTIVITY
    from .disclosure import financial_classes

    return bool(CARD_ACTIVITY.search(question.casefold()) and
                'card_available' not in financial_classes({'text': question}))


def requests_transaction_text(tool, question):
    # Description and memo reads have their own quoted-field display path.
    if tool != 'get_recent_transactions':
        return False
    from ..agent_output import PURPOSE_REQUEST
    return bool(PURPOSE_REQUEST.search(question.casefold()) or re.search(r'\b(?:descriptions|memos)\b', question, re.I))


def structured_filters_requested(tool, question):
    """Decide whether an otherwise empty structured plan has bank-owned filters."""
    record = next((key for key, (name, _) in TOOLS.items() if name == tool), None)
    if record is None or requests_transaction_text(tool, question):
        return False
    if record == 'card_purchases' and not card_purchase_question(question):
        return False
    schema = SCHEMAS[record]
    plan = schema(record=record, **dict.fromkeys(key for key in schema.model_fields if key != 'record'))
    evidence = _filter_evidence(plan, question)
    return bool(evidence.spec or evidence.missing)


def explicit_plan(tool, question):
    """Offer a model-free plan only for a read with a bank-verifiable projection."""
    record = next((key for key, (name, _) in TOOLS.items() if name == tool), None)
    if record is None or requests_transaction_text(tool, question):
        return None
    if record == 'card_purchases' and not card_purchase_question(question):
        return None
    schema = SCHEMAS[record]
    plan = schema(record=record, **dict.fromkeys(key for key in schema.model_fields if key != 'record'))
    evidence = _filter_evidence(plan, question)
    requested = evidence.spec
    direct = {'status', 'order', 'last reply', 'staff reply', 'origin', 'category', 'refund', 'aggregate_count',
              'total', 'type', 'merchant or payee', 'bill_type', 'amount_min', 'amount_max', 'excluded status'}
    if (direct.intersection(requested) or evidence.missing
            or 'period' in requested and requested['period'] not in FILTER_WORDS['period']):
        return plan.model_dump()
    return None


def query(conn, owner, plan, question):
    evidence = _filter_evidence(plan, question)
    spec, unapplied = evidence.spec, evidence.missing
    today = bank_day()
    if 'category' in spec and not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='transaction_categories'").fetchone():
        unapplied.append(spec.pop('category'))
    exact = spec.get('count') == 1 or bool(re.search(
        r'\b(?:one exact|a single|which single|the exact|that (?:one|particular)|the one|'
        r'the (?:amount|date|status) of (?:the|my) (?:\w+ ){0,3}(?:payment|bill|transfer|purchase))\b',
        question, re.I))
    if unapplied and (spec.get('total') or spec.get('aggregate_count') or exact):
        if exact:
            spec['single record'] = True
        return {'items': [], 'record_filter': {'record': plan.record, 'applied': spec, 'unapplied': unapplied, 'evidence_spans': evidence.spans}}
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
        kinds = {kind.upper() for kind in ('credit', 'debit') if kind in spec.get('type', '').split()}
        if len(kinds) == 1:
            clauses.append('c.kind=?')
            values.append(kinds.pop())
    elif plan.record == 'transactions' and (spec.get('type') or spec.get('origin')):
        transfer_type = spec.get('type')
        kind = {'internal transfers': 1, 'external transfers': 0}.get(transfer_type)
        type_check = ' AND t.internal=?' if kind is not None else ''
        if spec.get('origin') == 'qr':
            type_check += " AND EXISTS (SELECT 1 FROM transfer_sources s WHERE s.transfer_id=t.id AND s.origin='qr')"
        clauses.append('''EXISTS (SELECT 1 FROM transfers t
            WHERE ((t.transaction_id=r.id AND t.from_account=r.account_id)
            OR EXISTS (SELECT 1 FROM transaction_details d WHERE d.transaction_id=r.id AND d.transfer_id=t.id))
            ''' + type_check + ')')
        if kind is not None:
            values.append(kind)
    if party := spec.get('merchant or payee'):
        party_start = len(values)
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
        # An unknown phrase is not evidence that the customer spent zero.
        # Check name existence separately from date, direction and other limits.
        exists = conn.execute(f'SELECT 1 FROM {source} WHERE {ownership}=? AND {clauses[-1]} LIMIT 1',
                              (owner, *values[party_start:])).fetchone()
        if not exists:
            return {'items': [], 'unknown_counterparty': True,
                    'record_filter': {'record': plan.record, 'applied': spec, 'unapplied': unapplied}}
    if category := spec.get('category'):
        from ..insights import category as spending_category
        conn.create_function('spending_category', 2, lambda description, assigned: spending_category(
            {'description': description or '', 'category': assigned}), deterministic=True)
        clauses.append('spending_category(r.description,(SELECT category FROM transaction_categories '
                       'WHERE transaction_id=r.id))=?')
        values.append(category)
    if spec.get('refund'):
        clauses.append("EXISTS (SELECT 1 FROM product_transaction_details p WHERE p.transaction_id=r.id AND p.kind='TRANSFER_REFUND')")
    if spec.get('staff reply'):
        clauses.append('EXISTS (SELECT 1 FROM ticket_messages m WHERE m.ticket_id=r.id AND m.author_id<>r.owner_id)')
    if author := spec.get('last reply'):
        relation = '=' if author == 'customer' else '<>'
        clauses.append('(SELECT m.author_id FROM ticket_messages m WHERE m.ticket_id=r.id '
                       'ORDER BY m.created_at DESC,m.rowid DESC LIMIT 1) ' + relation + ' r.owner_id')
    if status := spec.get('status'):
        if status == 'overdue':
            clauses.extend(("r.status='UNPAID'", 'r.due_date<?'))
            values.append(today.isoformat())
        else:
            clauses.append(status_column + '=?')
            values.append(status.upper())
    if excluded := spec.get('excluded status'):
        if spec.get('excluded type') == 'transfers':
            clauses.append('''NOT (r.status=? AND EXISTS (SELECT 1 FROM transfers t
                            WHERE (t.transaction_id=r.id AND t.from_account=r.account_id)
                               OR EXISTS (SELECT 1 FROM transaction_details d
                                          WHERE d.transaction_id=r.id AND d.transfer_id=t.id)))''')
        else:
            clauses.append(status_column + '<>?')
        values.append(excluded.upper())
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
    result = {'items': [dict(row) for row in items], 'record_filter': {'record': plan.record, 'applied': spec, 'unapplied': unapplied, 'evidence_spans': evidence.spans}}
    if spec.get('total') or spec.get('aggregate_count'):
        amount_field = 'r.amount_vnd' if spec.get('total') else '1'
        group_column = None
        if plan.record == 'transactions' and 'direction' not in spec:
            group_column = 'r.direction'
        elif plan.record == 'bills' and 'status' not in spec:
            group_column = 'r.status'
        grouping = f', {group_column} AS bucket' if group_column else ''
        scope = f'SELECT {amount_field} AS amount{grouping} {where}'
        if 'count' in spec and not evidence.preview_count:
            scope += f' ORDER BY {order_by},r.id LIMIT ?'
            values.append(spec['count'])
        aggregate = 'COUNT(*),COALESCE(SUM(amount),0)'
        if group_column:
            groups = conn.execute(f'SELECT bucket,{aggregate} FROM ({scope}) GROUP BY bucket', values).fetchall()
            result['groups'] = {key: ({'count': count, 'total_vnd': value} if spec.get('total') else {'count': count})
                                for key, count, value in groups}
            if len(groups) != 1:
                return result
            # Legacy consumers can still read a scalar for a single populated group.
            _, count, total = groups[0]
        else:
            count, total = conn.execute(f'SELECT {aggregate} FROM ({scope})', values).fetchone()
        result['matching_records'] = count
        if spec.get('total'):
            result['total_vnd'] = total
    return result


def render(conn, run, plan, vault, *, unfiltered=False, question=''):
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
    if result.get('unknown_counterparty'):
        from .customer_quotes import display
        name = display(vault.restore(applied['merchant or payee']))
        lines = [f'I found no transaction with "{name}".']
        for condition in observed['unapplied']:
            lines.append(f'I could not filter by "{display(vault.restore(condition))}".')
        return '\n'.join(lines)
    labels = ', '.join(f'{key.replace("_", " ")} = {quote(value, vault) if key == "merchant or payee" else value}'
                       for key, value in applied.items() if key not in ('aggregate_count', 'total'))
    lines = [f'Your {plan.record.replace("_", " ")}.' + (f' Filter: {labels}.' if labels else '')]
    if question and applied:
        from .customer_quotes import display
        words = question.casefold().replace('’', "'")
        phrases = []
        for left, right in observed.get('evidence_spans', []):
            if 0 <= left < right <= len(words) and right - left <= 64:
                phrase = display(words[left:right])
                if phrase not in phrases:
                    phrases.append(phrase)
        if phrases:
            lines.append('Matched wording: ' + ', '.join(f'“{phrase}”' for phrase in phrases) + '.')
    if unfiltered and not applied:
        lines.append('No filter was applied.')
    if observed['unapplied']:
        from .customer_quotes import display
        for condition in observed['unapplied']:
            if condition == 'exclusion requested':
                lines.append('Not applied: exclusion requested.')
            else:
                lines.append(f'I could not filter by "{display(vault.restore(condition))}".')
        if applied.get('total') or applied.get('aggregate_count'):
            lines.append(f'I could not calculate the requested figure. Check {screen}.')
            return '\n'.join(lines)
        if applied.get('single record'):
            lines.append(f'I could not identify the requested record. Check {screen}.')
            return '\n'.join(lines)
        lines.append(f'Check {screen} for the full result.')
    if 'groups' in result:
        buckets = (('out', 'Money out'), ('in', 'Money in')) if plan.record == 'transactions' else (
            ('PAID', 'Paid bills'), ('UNPAID', 'Unpaid bills'))
        for key, label in buckets:
            group = result['groups'].get(key, {'count': 0, 'total_vnd': 0})
            count = group['count']
            value = (f"Total across {count} matching records: {amount(group['total_vnd'])}." if applied.get('total')
                     else f'Matching records: {count}.')
            lines.append(f'{label} — {value}')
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
        if plan.record == 'bills' and applied.get('status') == 'paid' and values['date']:
            paid = business_day(item['date']) if 'T' in item['date'] else values['date']
            values['date'] = 'Paid on ' + paid
        parts = [key, *([values[applied['fields']]] if applied.get('fields') else values.values())]
        lines.append(' · '.join(v for v in parts if v) or 'Matching record.')
    if not result['items']:
        lines.append('No matching records were returned.')
    return '\n'.join(lines)
