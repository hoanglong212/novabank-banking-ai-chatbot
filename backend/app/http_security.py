"""Bounded JSON bodies and security headers for the API and compiled UI."""
import json
import logging
import time
import uuid
import re
from .request_context import request_id as correlation

log = logging.getLogger('novabank.http')
if not log.handlers:
    log.addHandler(logging.StreamHandler())
log.setLevel(logging.INFO)
log.propagate = False


class PrivateAccessLog(logging.Filter):
    """Uvicorn's default access record contains the full path and query string."""
    def filter(self, record):
        if isinstance(record.args, tuple) and len(record.args) == 5:
            peer, method, _path, version, status = record.args
            record.args = (peer, method, '[path omitted]', version, status)
        return True


PASSWORD_CHANGE_ROUTES = {
    ('GET', '/api/me'),
    ('POST', '/api/auth/logout'),
    ('POST', '/api/customer/profile/change'),
    ('POST', '/api/actions/confirm'),
}


class HttpSecurity:
    def __init__(self, app):
        self.app = app
        access = logging.getLogger('uvicorn.access')
        if not any(isinstance(f, PrivateAccessLog) for f in access.filters):
            access.addFilter(PrivateAccessLog())

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http' and scope['method'] == 'POST' and scope['path'] == '/api/customer/beneficiaries/lookup':
            from .recipient_security import audited_lookup
            return await audited_lookup(self.dispatch, scope, receive, send)
        if scope['type'] == 'http' and scope['path'].startswith('/api/admin/'):
            from .central_audit import admin_response
            from starlette.concurrency import run_in_threadpool

            async def audit_send(message):
                if message['type'] == 'http.response.start' and message['status'] != 422:
                    await run_in_threadpool(admin_response, scope, message['status'])
                await send(message)
            return await self.dispatch(scope, receive, audit_send)
        return await self.dispatch(scope, receive, send)

    async def dispatch(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        if scope['path'].rstrip('/') in ('/docs', '/docs/oauth2-redirect', '/redoc', '/openapi.json'):
            from .config import setting
            if setting('NOVABANK_DEV_ROUTES') != '1':
                from starlette.responses import JSONResponse
                return await JSONResponse({'detail': 'Not found'}, status_code=404)(scope, receive, send)
        # Limit even public endpoints when a signed first-login bearer is presented.
        if (scope['method'], scope.get('path')) not in PASSWORD_CHANGE_ROUTES:
            from .auth import restricted_bearer
            if any(restricted_bearer(value) for name, value in scope.get('headers', []) if name == b'authorization'):
                from starlette.responses import JSONResponse
                await JSONResponse({'code': 'PASSWORD_CHANGE_REQUIRED'}, status_code=403,
                                   headers={'Cache-Control': 'no-store'})(scope, receive, send)
                return
        # Reject the entire developer namespace before body parsing/authentication.
        # Use the ASGI peer only; forwarded headers cannot grant local-lab access.
        if scope.get('path', '').rstrip('/').startswith('/api/dev/') or scope.get('path', '').rstrip('/') == '/api/dev':
            from .api.routes.dev import permitted
            if not permitted((scope.get('client') or ('unknown',))[0]):
                await send({'type': 'http.response.start', 'status': 404,
                            'headers': [(b'content-type', b'application/json'), (b'cache-control', b'no-store')]})
                await send({'type': 'http.response.body', 'body': b'{"detail":"Not found"}'})
                return
        supplied = dict(scope.get('headers', [])).get(b'x-request-id', b'').decode('ascii', errors='replace')
        started = time.perf_counter(); request_id = supplied if re.fullmatch(r'[A-Za-z0-9._:-]{1,80}', supplied) else uuid.uuid4().hex; status = 500
        max_bytes = 4 * 1024 * 1024
        # Documents authenticate before consuming their bounded 5 MiB multipart stream.
        document_upload = scope['method'] == 'POST' and scope.get('path', '').rstrip('/') == '/api/documents'
        if scope['method'] in ('POST', 'PUT', 'PATCH') and not document_upload:
            parts, total = [], 0
            while True:
                message = await receive()
                if message['type'] == 'http.disconnect':
                    return
                chunk = message.get('body', b''); total += len(chunk)
                if total > max_bytes:
                    await send({'type': 'http.response.start', 'status': 413, 'headers': [(b'content-type', b'application/json'), (b'cache-control', b'no-store')]})
                    await send({'type': 'http.response.body', 'body': b'{"detail":"Request body exceeds 4 MB."}'})
                    return
                parts.append(chunk)
                if not message.get('more_body'):
                    break
            body, original = b''.join(parts), receive
            first = True
            async def buffered():
                nonlocal first
                if first:
                    first = False
                    return {'type': 'http.request', 'body': body, 'more_body': False}
                return await original()
            receive = buffered
        async def secured(message):
            nonlocal status
            if message['type'] == 'http.response.start':
                status = message['status']; headers = list(message.get('headers', [])); names = {key.lower() for key, _ in headers}
                values = {
                    b'x-content-type-options': b'nosniff', b'x-frame-options': b'DENY', b'referrer-policy': b'no-referrer',
                    # QR Pay requests camera access only after an explicit user action.
                    b'permissions-policy': b'camera=(self), microphone=(), geolocation=()', b'x-request-id': request_id.encode(),
                    b'content-security-policy': b"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://cdn.vietqr.io https://api.vietqr.io; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'",
                }
                if scope.get('path') in ('/docs', '/docs/oauth2-redirect', '/redoc'):
                    # FastAPI's documentation shell uses its versioned CDN assets and inline initializer.
                    # This exception is scoped to documentation, never the banking application.
                    values[b'content-security-policy'] = b"default-src 'self'; script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; img-src 'self' data: https://fastapi.tiangolo.com; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
                if scope.get('scheme') == 'https':
                    values[b'strict-transport-security'] = b'max-age=31536000'
                if scope.get('path', '').startswith('/api/'):
                    values[b'cache-control'] = b'no-store'
                headers.extend((k, v) for k, v in values.items() if k not in names)
                message['headers'] = headers
            await send(message)
        try:
            from .recipient_security import peer_address
            # ASGI peer only: arbitrary X-Forwarded-For values are not trusted.
            peer_token = peer_address.set((scope.get('client') or ('unknown',))[0])
            correlation_token = correlation.set(request_id)
            await self.app(scope, receive, secured)
        finally:
            correlation.reset(correlation_token)
            peer_address.reset(peer_token)
            # Paths can include identifiers; never log query strings, request bodies or credentials.
            log.info(json.dumps({'event': 'http_request', 'request_id': request_id, 'method': scope['method'],
                'status': status, 'elapsed_ms': round((time.perf_counter()-started)*1000)}))
