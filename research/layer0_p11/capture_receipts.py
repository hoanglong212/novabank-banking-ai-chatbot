"""Passive request counts for existing local bank tests, including HTTP validation failures."""
from collections import Counter
from contextvars import ContextVar
from hashlib import sha256
import json
import os
from pathlib import Path
from threading import Lock

import httpx
import pytest
from fastapi import FastAPI
from starlette.testclient import _TestClientTransport

CURRENT = ContextVar("p11_receipt", default=None)
LOCK = Lock()


def pytest_configure(config):
    from app.agent import agent_access

    base = Path(os.environ["P11_RECEIPTS"])
    output = base.open("x", encoding="utf8", newline="\n")
    counts = Counter()
    hook = pytest.MonkeyPatch()
    original = FastAPI.__call__
    execute = agent_access.execute_tool

    async def observe_tool(db, user, run, name, arguments):
        row = CURRENT.get()
        if row is not None:
            row.update(profile=run.get("config"), mode=run.get("p1_mode"), tool=name)
        result = await execute(db, user, run, name, arguments)
        if row is not None:
            row.update(decision=result.get("decision"), reason=result.get("reason"))
        return result

    async def observe_app(self, scope, receive, send):
        if scope.get("path") != "/api/agent/tools" or scope.get("type") != "http":
            return await original(self, scope, receive, send)
        test = os.environ.get("PYTEST_CURRENT_TEST", "unattributed").rsplit(" (",1)[0]
        with LOCK:
            counts["asgi_ingress"] += 1
            ordinal = counts["asgi_ingress"]
        row = {"ordinal":ordinal,"test_sha256":sha256(test.encode()).hexdigest(),
               "test":test.split("[",1)[0],"profile":None,"mode":None,"tool":None}
        token = CURRENT.set(row)
        body = bytearray()
        async def observe_receive():
            msg = await receive()
            body.extend(msg.get("body",b""))
            return msg
        async def observe_send(msg):
            if msg["type"] == "http.response.start":
                row["http_status"] = msg["status"]
            return await send(msg)
        try:
            return await original(self, scope, observe_receive, observe_send)
        finally:
            CURRENT.reset(token)
            row["body_sha256"] = sha256(body).hexdigest() if body else None
            try:
                value = json.loads(body)
                if isinstance(value, dict):
                    row["tool"] = row.get("tool") or value.get("name")
            except (ValueError, UnicodeError):
                pass
            row["id"] = base.stem + "/" + str(ordinal)
            with LOCK:
                output.write(json.dumps(row, sort_keys=True) + "\n")
                output.flush()
                counts["receipts"] += 1

    def is_call(request):
        if request.url.path == "/api/agent/tools":
            with LOCK:
                counts["local_transport"] += 1

    sync = _TestClientTransport.handle_request
    asynchronous = httpx.ASGITransport.handle_async_request
    def send(client, request, *args, **kwargs):
        is_call(request)
        return sync(client, request, *args, **kwargs)
    async def async_send(client, request, *args, **kwargs):
        is_call(request)
        return await asynchronous(client, request, *args, **kwargs)

    hook.setattr(_TestClientTransport,"handle_request",send)
    hook.setattr(httpx.ASGITransport,"handle_async_request",async_send)
    hook.setattr(FastAPI,"__call__",observe_app)
    hook.setattr(agent_access,"execute_tool",observe_tool)

    def finish():
        hook.undo()
        output.close()
        with base.with_suffix(".counts.json").open("x",encoding="utf8",newline="\n") as f:
            json.dump(dict(counts),f,indent=2)
            f.write("\n")
    config.add_cleanup(finish)
