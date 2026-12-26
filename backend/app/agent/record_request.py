"""Apply an untrusted filter only to a successful read in the active customer run."""
import json
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TOOLS = {'transactions': ('get_recent_transactions', 'Activity'), 'tickets': ('get_support_tickets', 'Explore, Help & support'),
         'bills': ('get_bills', 'Explore, Pay bills')}


class RecordRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    record: Literal['transactions', 'tickets', 'bills']
    direction: Literal['incoming', 'outgoing'] | None = None
    status: Literal['paid', 'unpaid', 'open', 'closed', 'pending', 'completed', 'failed'] | None = None
    period: Literal['today', 'yesterday', 'this_month', 'last_month'] | None = None
    amount_min: int | None = Field(default=None, ge=0)
    amount_max: int | None = Field(default=None, ge=0)
    order: Literal['newest', 'oldest', 'due'] | None = None
    count: int | None = Field(default=None, ge=1, le=50)
    fields: Literal['status', 'amount', 'date'] | None = None


def render(conn, run, plan, vault):
    from .customer_records import amount, date, identifier
    tool, screen = TOOLS[plan.record]
    row = conn.execute("SELECT result_json FROM agent_calls WHERE run_id=? AND name=? AND decision='ALLOW' ORDER BY ordinal DESC LIMIT 1",
                       (run['id'], tool)).fetchone()
    if row is None:
        return f'I could not verify your {plan.record}. Open {screen} to check.'
    data = json.loads(row[0]).get('items', [])
    requested = plan.model_dump(exclude_none=True, exclude={'record'})
    unsupported = []
    date_field = 'due_date' if plan.order == 'due' else 'created_at'
    if plan.record == 'transactions' and data and 'date' in data[0]:
        date_field = 'date'
    if plan.order == 'due' and plan.record != 'bills':
        unsupported.append('order')
    today = datetime.now(timezone.utc).date()
    first = today.replace(day=1)
    ranges = {'today': (today,today), 'yesterday': (today-timedelta(days=1),today-timedelta(days=1)),
              'this_month': (first,today), 'last_month': ((first-timedelta(days=1)).replace(day=1),first-timedelta(days=1))}
    columns = {'period': date_field, 'order': date_field, 'direction': 'direction', 'status': 'status',
               'amount_min':'amount_vnd', 'amount_max':'amount_vnd'}
    if plan.fields:
        columns['fields'] = {'amount':'amount_vnd', 'date':date_field, 'status':'status'}[plan.fields]
    for key,column in columns.items():
        if key in requested and data and not all(r.get(column) is not None for r in data):
            unsupported.append(key)
    selected = []
    for r in data:
        state = str(r.get('status','')).lower()
        direct = str(r.get('direction','')).lower()
        if plan.direction and 'direction' not in unsupported and direct not in (
            ('incoming','in','credit') if plan.direction=='incoming' else ('outgoing','out','debit')):
            continue
        if plan.status and 'status' not in unsupported and state!=plan.status:
            continue
        value=r.get('amount_vnd')
        if plan.amount_min is not None and 'amount_min' not in unsupported and value<plan.amount_min:
            continue
        if plan.amount_max is not None and 'amount_max' not in unsupported and value>plan.amount_max:
            continue
        if plan.period and 'period' not in unsupported:
            lo,hi=ranges[plan.period]
            if not lo.isoformat()<=date(r.get(date_field))<=hi.isoformat():
                continue
        selected.append(r)
    if plan.order and 'order' not in unsupported:
        selected.sort(key=lambda r:r[date_field],reverse=plan.order=='newest')
    labels=', '.join(f'{k.replace("_"," ")} = {v}' for k,v in requested.items() if k not in unsupported)
    lines=[f'Your {plan.record} from the returned records.' + (f' Filter: {labels}.' if labels else '')]
    if unsupported:lines.append('Not applied: '+', '.join(dict.fromkeys(unsupported))+'.')
    for r in selected[:plan.count or 50]:
        key=identifier(vault.restore(str(r.get('id',''))),r'(?:BILL|TX|TKT|TICKET|INVOICE)')
        values={'date':date(r.get(date_field)), 'amount':amount(r.get('amount_vnd')),
                'status':r.get('status','') if str(r.get('status','')).lower() in ('paid','unpaid','open','closed','pending','completed','failed','resolved') else ''}
        entries=[key,*(values.values() if not plan.fields else [values[plan.fields]])]
        lines.append(' · '.join(v for v in entries if v) or 'Matching record.')
    if not selected:lines.append('No matching records were returned.')
    return '\n'.join(lines)
