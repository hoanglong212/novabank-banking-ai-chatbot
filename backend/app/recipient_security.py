"""Bank-owned recipient lookup budgets and audit records."""
import json
import re
from .request_context import source_ip as peer_address

import jwt
from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from .identity import digest, quota, timestamp, transaction

WINDOW = 300


def _retry_after(conn, scope, subject, maximum, stamp):
    allowed = quota(conn, scope, subject, maximum, WINDOW, stamp)
    key = digest(subject)
    penalty = conn.execute('SELECT strikes, blocked_until FROM recipient_backoff WHERE scope=? AND subject_hash=?',
                           (scope, key)).fetchone()
    if allowed and not penalty:
        return 0
    strikes = min(7, penalty['strikes'] + 1) if penalty else 1
    # Preserve the original quota window. Repeated rejected requests extend
    # the enforced cooldown even across a window boundary.
    window_end = stamp - stamp % WINDOW + WINDOW if not allowed else stamp
    until = max(window_end, penalty['blocked_until'] if penalty else stamp)
    until = min(stamp + 900, until + 5 * 2 ** (strikes - 1))
    conn.execute('INSERT OR REPLACE INTO recipient_backoff VALUES (?,?,?,?)', (scope, key, strikes, until))
    return until - stamp


def limit(db, user):
    stamp = timestamp()
    with transaction(db) as conn:
        conn.execute('DELETE FROM recipient_backoff WHERE blocked_until<=?', (stamp,))
        user_delay = _retry_after(conn, 'recipient:user', user.id, 30, stamp)
        ip_delay = _retry_after(conn, 'recipient:ip', peer_address.get(), 60, stamp)
    if delay := max(user_delay, ip_delay):
        raise HTTPException(429, 'Too many recipient lookups. Try again later.', headers={'Retry-After': str(delay)})


def record_lookup(scope, body, status):
    from .auth import session_claims
    from .database import now
    from .dependencies import get_db
    from .posting import audit

    caller = 'anonymous'
    for header, value in scope['headers']:
        if header == b'authorization' and value.startswith(b'Bearer '):
            try:
                caller = session_claims(value[7:])['sub']
            except jwt.InvalidTokenError:
                pass
            break
    target = '[unavailable]'
    try:
        payload = json.loads(body)
        if isinstance(payload, dict):
            bank, account = payload.get('bank'), payload.get('account_id')
            if (isinstance(bank, str) and re.fullmatch(r'[\w .-]{1,80}', bank)
                    and isinstance(account, str) and re.fullmatch(r'[\w.-]{1,40}', account)):
                target = f'{bank}:{account}'
    except (ValueError, UnicodeError, RecursionError):
        pass
    result = {200: 'FOUND', 404: 'UNAVAILABLE', 429: 'RATE_LIMITED'}.get(status, f'HTTP_{status}')
    with transaction(get_db()) as conn:
        audit(conn, caller, 'BENEFICIARY_LOOKUP', target, result, now(), outcome=result,
              ip=(scope.get('client') or ('unknown',))[0])


async def audited_lookup(app, scope, receive, send):
    # A schema rejection has no lookup target. Other responses are audited.
    body = bytearray()
    response_started = False

    async def observed_receive():
        message = await receive()
        if message['type'] == 'http.request' and len(body) < 4096:
            body.extend(message.get('body', b'')[:4096 - len(body)])
        return message

    async def observed_send(message):
        nonlocal response_started
        if message['type'] == 'http.response.start':
            response_started = True
            if message['status'] != 422:
                await run_in_threadpool(record_lookup, scope, body, message['status'])
        await send(message)

    try:
        await app(scope, observed_receive, observed_send)
    except Exception:
        if not response_started:
            await run_in_threadpool(record_lookup, scope, body, 500)
        raise
