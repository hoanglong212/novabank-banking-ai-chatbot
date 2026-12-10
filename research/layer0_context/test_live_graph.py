"""Optional test-only legacy LangGraph smoke, outside the delegated route matrix."""
import json
import os
from pathlib import Path
import sys
import time

import httpx
import pytest


@pytest.mark.skipif('CONTEXT_GRAPH_OUTPUT' not in os.environ, reason='Explicit loopback model run required')
def test_real_legacy_balance(tmp_path, monkeypatch):
    repo = Path(os.environ['CONTEXT_GRAPH_REPO'])
    sys.path[:0] = [str(repo/'backend'), str(repo)]
    monkeypatch.setenv('DB_PATH', str(tmp_path/'bank.sqlite3'))
    monkeypatch.setenv('BANK_WORKER_ENABLED','false')
    monkeypatch.setenv('LEGACY_AGENT_TEST_MODE','true')
    monkeypatch.setenv('LLM_PROVIDER','langgraph')
    monkeypatch.setenv('OLLAMA_MODEL','qwen2.5:7b')
    monkeypatch.setenv('OLLAMA_URL','http://127.0.0.1:11434')
    from tests.acceptance_helpers import login
    from app.main import app
    from fastapi.testclient import TestClient
    with TestClient(app) as bank:
        who = login(bank)
        cid = bank.post('/api/conversations', headers=who, json={'title':'LangGraph smoke'}).json()['id']
        models = httpx.get('http://127.0.0.1:11434/api/tags').json()['models']
        digest = next(m['digest'] for m in models if m['name']=='qwen2.5:7b')
        start = time.perf_counter()
        result = bank.post(f'/api/conversations/{cid}/messages',headers=who,json={'content':'What is my account balance?'})
        body = result.json()
        row = dict(model_digest=digest, http=result.status_code, source=body.get('response_source'),
                   answer=body.get('message',{}).get('content'), elapsed_ms=round(1000*(time.perf_counter()-start)),
                   tools=[{k:event.get(k) for k in ('tool_name','decision','reason_code','executed')} for event in body.get('tool_events',[])])
        with Path(os.environ['CONTEXT_GRAPH_OUTPUT']).open('x',encoding='utf8') as f:
            json.dump(row,f,indent=2)
        assert result.status_code==200 and row['source']=='langgraph'
        assert '12,500,000' in row['answer']
