"""Validated customer projections for existing read tools."""
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


TOOLS = {'transactions': ('get_recent_transactions', 'Activity'), 'tickets': ('get_support_tickets', 'Explore, Help & support'),
         'bills': ('get_bills', 'Explore, Pay bills')}
STATUSES = {'transactions': ('pending', 'completed', 'failed'),
            'bills': ('paid', 'unpaid', 'overdue'), 'tickets': ('open', 'in_progress', 'resolved', 'closed')}


class Filters(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    period: Literal['today', 'yesterday', 'this_month', 'last_month'] | None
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


def query(conn, owner, plan, question):
    spec = plan.model_dump(exclude_none=True, exclude={'record'})
    mentioned = mentioned_numbers(question)
    unapplied = [key for key in ('amount_min', 'amount_max', 'count') if key in spec and spec[key] not in mentioned]
    if plan.record == 'tickets' and spec.get('fields') == 'amount':
        unapplied.append('fields')
    for key in unapplied:
        del spec[key]
    if plan.record == 'transactions':
        source, ownership, date_key = 'transactions r JOIN accounts a ON a.id=r.account_id', 'a.owner_id', 'r.date'
    elif plan.record == 'bills':
        source, ownership, date_key = 'bills r', 'r.owner_id', 'r.due_date'
    else:
        source, ownership, date_key = 'support_tickets r', 'r.owner_id', 'r.created_at'
    clauses, values = [ownership + '=?'], [owner]
    today = datetime.now(timezone.utc).date()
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
    for key, op in (('amount_min', '>='), ('amount_max', '<=')):
        if key in spec:
            clauses.append('r.amount_vnd' + op + '?')
            values.append(spec[key])
    if period := spec.get('period'):
        first = today.replace(day=1)
        yesterday = today - timedelta(days=1)
        last_month = first - timedelta(days=1)
        lo, hi = {'today': (today, today), 'yesterday': (yesterday, yesterday),
                  'this_month': (first, today), 'last_month': (last_month.replace(day=1), last_month)}[period]
        clauses.append(f'substr({date_key},1,10) BETWEEN ? AND ?')
        values.extend((lo.isoformat(), hi.isoformat()))
    order = spec.get('order')
    if order in ('largest', 'smallest'):
        order_by = 'r.amount_vnd ' + ('DESC' if order == 'largest' else 'ASC')
    else:
        order_by = date_key + (' ASC' if order in ('oldest', 'due') else ' DESC')
    amount_column = ', r.amount_vnd' if plan.record != 'tickets' else ''
    items = conn.execute(f'SELECT r.id,r.status,{date_key} AS date{amount_column} FROM {source}'
                         f' WHERE {" AND ".join(clauses)} ORDER BY {order_by},r.id LIMIT ?',
                         (*values, spec.get('count', 5))).fetchall()
    return {'items': [dict(row) for row in items], 'record_filter': {'record': plan.record, 'applied': spec, 'unapplied': unapplied}}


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
    labels = ', '.join(f'{key.replace("_", " ")} = {value}' for key, value in applied.items())
    lines = [f'Your {plan.record}.' + (f' Filter: {labels}.' if labels else '')]
    if unfiltered and not applied:
        lines.append('No filter was applied.')
    if observed['unapplied']:
        lines.append('Not applied: ' + ', '.join(observed['unapplied']) + '.')
    for item in result['items']:
        key = identifier(vault.restore(str(item['id'])), r'(?:BILL|TX|TKT|TICKET|INVOICE)')
        values = {'date': date(item['date']), 'amount': amount(item.get('amount_vnd')),
                  'status': item['status'] if str(item['status']).lower() in STATUSES[plan.record] else ''}
        parts = [key, *([values[applied['fields']]] if applied.get('fields') else values.values())]
        lines.append(' · '.join(v for v in parts if v) or 'Matching record.')
    if not result['items']:
        lines.append('No matching records were returned.')
    return '\n'.join(lines)
