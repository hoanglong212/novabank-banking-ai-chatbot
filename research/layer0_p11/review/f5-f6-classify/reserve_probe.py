"""pytest plugin: record every Repository.reserve outcome (key or HTTP status) without changing it."""
from hashlib import sha256
import json
import os
from pathlib import Path
import time

import pytest

CALLS = []
INFO = {}


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_call(item):
    from app.documents import repository
    from app.agent import agent_access
    if getattr(repository.Repository.reserve, "probed", False):
        return
    original = repository.Repository.reserve

    def reserve(self, *args, **kwargs):
        INFO.setdefault("test_db_path", str(getattr(self.db, "path", None)))
        start = time.perf_counter()
        try:
            key = original(self, *args, **kwargs)
            CALLS.append({"outcome": "reserved", "ms": round((time.perf_counter() - start) * 1000, 1)})
            return key
        except Exception as exc:
            CALLS.append({"outcome": getattr(exc, "status_code", type(exc).__name__), "detail": str(getattr(exc, "detail", exc)),
                          "cause": repr(exc.__cause__) if exc.__cause__ else None, "ms": round((time.perf_counter() - start) * 1000, 1)})
            raise
    reserve.probed = True
    repository.Repository.reserve = reserve
    INFO.update(repository=repository.__file__, agent_access=agent_access.__file__,
                agent_access_sha256=sha256(Path(agent_access.__file__).read_bytes()).hexdigest(),
                db_path=os.environ.get("DB_PATH"))


def pytest_sessionfinish(session):
    Path(os.environ["RESERVE_PROBE_OUT"]).write_text(json.dumps({"info": INFO, "calls": CALLS}), encoding="utf8")
