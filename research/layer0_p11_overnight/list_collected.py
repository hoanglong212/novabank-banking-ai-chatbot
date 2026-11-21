"""Record exact pytest node IDs and source paths, including modules outside pytest rootdir."""
import json
import os
from pathlib import Path


def pytest_collection_finish(session):
    repo = Path.cwd()
    payload = [[item.nodeid,Path(item.path).resolve().relative_to(repo).as_posix()] for item in session.items]
    Path(os.environ["P11_NODE_LIST"]).write_text(json.dumps(payload,ensure_ascii=True),encoding="utf8")
