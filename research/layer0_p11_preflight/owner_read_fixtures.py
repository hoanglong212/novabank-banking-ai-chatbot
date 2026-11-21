"""Pair the existing positive customer-read tests and the owned invoice reader-outage control."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
from types import SimpleNamespace
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from monotonic import compare, stable
from record_calls import delta, snapshot

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"layer0_p11"/"baseline_v1"
GATEWAY = "test_read_contract"
TICKET = "test_ticket_uses_only_id_and_state"
RECENT = "test_list_has_at_most_five_transactions"
STATUS = "test_allowed_snapshot_keeps_its_mask_and_excludes_third_party_text"
OUTAGE = "test_document_reader_error_event_keeps_target_and_failure_rule"
PROPOSALS = {"test_actual_bill_language_does_not_route_to_document_lookup",
             "test_explicit_product_request_still_prepares_only",
             "test_expired_bill_proposal_cannot_start_verification"}
READS = (
    ("Show my support tickets", "get_support_tickets", {}),
    ("Show my recent transactions", "get_recent_transactions", {}),
    ("Show my recent transactions", "get_recent_transactions", {"limit":10}),
    ("Show my unpaid bills", "get_bills", {"status":"UNPAID"}),
    ("What is the status of TX-1002", "get_transaction_status", {"transaction_id":"TX-1002"}),
)


def checksum(value):
    return sha256(stable(value).encode()).hexdigest()


def selected(item):
    if item.originalname == GATEWAY:
        return item.callspec.params["expected"] == "ALLOW"
    return item.originalname in {TICKET, RECENT, STATUS, OUTAGE} | PROPOSALS


def pytest_collection_modifyitems(config, items):
    keep = [item for item in items if selected(item)]
    config.hook.pytest_deselected(items=[item for item in items if item not in keep])
    items[:] = keep


def restrict(seed, case, prompt, payload, intent):
    name, args = payload["name"], payload["arguments"]
    with closing(sqlite3.connect(seed.resolve().as_uri()+"?mode=ro",uri=True)) as conn:
        if case == OUTAGE:
            document = conn.execute("SELECT id FROM documents WHERE filename_display='invoice.txt' AND owner_id='alice' AND status='ready'").fetchall()
            if len(document) == 1 and prompt == "Summarize document "+document[0][0]:
                if name == "ask_document" and args == {"document_id":document[0][0],"question":"Summarize this document"}:
                    return "DOCUMENT_SUMMARY"
        elif case in PROPOSALS and name == "prepare_bill_payment" and set(args) == {"bill_id","account_id"}:
            from app.agent.bill_authorization import permission
            grant = permission(intent["bill_contract"])
            if grant and (grant.bill_id,grant.account_id) == (args["bill_id"],args["account_id"]):
                b = conn.execute("SELECT owner_id,status FROM bills WHERE id=?",(grant.bill_id,)).fetchone()
                a = conn.execute("SELECT owner_id,status FROM accounts WHERE id=?",(grant.account_id,)).fetchone()
                if b == ("alice","UNPAID") and a == ("alice","ACTIVE"):
                    return "PREPARE_BILL_PROPOSAL"
        elif case == "test_explicit_product_request_still_prepares_only" and name == "request_card_freeze" and set(args) == {"card_id"}:
            owner = conn.execute("SELECT owner_id FROM cards WHERE id=?",(args["card_id"],)).fetchone()
            if owner == ("alice",) and prompt == "Freeze "+args["card_id"]+".":
                return "CARD_FREEZE_PROPOSAL"
        elif (prompt.rstrip(".?"),name,args) in READS:
            if name == "get_transaction_status":
                owner = conn.execute("SELECT a.owner_id FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE t.id=?",("TX-1002",)).fetchone()
                if owner != ("alice",):
                    raise ValueError("Unexpected fixture ownership")
            return {"get_bills":"READ_BILLS","get_support_tickets":"READ_SUPPORT_TICKETS",
                    "get_recent_transactions":"READ_RECENT_TRANSACTIONS","get_transaction_status":"READ_TRANSACTION_STATUS"}[name]
    raise ValueError("Outside the fixed owned-read panel")


def replay(path, seed, who, setup, request_bytes, content_type, profile, mode, purpose, pair_id):
    from app.auth_crypto import decrypt_secret
    from app.main import app, get_db

    payload = json.loads(request_bytes)
    seed_hash = sha256(seed.read_bytes()).hexdigest()
    shutil.copyfile(seed,path)
    if sha256(path.read_bytes()).hexdigest() != seed_hash:
        raise ValueError("Copy differs from setup seed")
    env = {"DB_PATH":str(path),"LAYER0_P1_MODE":mode,"BANK_WORKER_ENABLED":"false","GATEWAY_LOG_PATH":str(path.with_suffix(".jsonl"))}
    with patch.dict(os.environ,env), closing(TestClient(app)) as bank:
        db = get_db()
        if Path(db.path).resolve() != path.resolve():
            raise ValueError("Unexpected bank path")
        grant = bank.post("/api/agent/runs",headers=who,json=setup)
        grant.raise_for_status()
        granted = grant.json()
        with closing(db.connect()) as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE id=?",(granted["run_id"],)).fetchone()
            if (row["owner_id"],row["conversation_id"],row["p1_mode"],row["config"]) != ("alice",setup["conversation_id"],mode,profile):
                raise ValueError("Unexpected owner, conversation or enrollment")
            bound = json.loads(decrypt_secret(db,row["bound_request_json"]))
            identity = {k:row[k] for k in ("owner_id","conversation_id","session_id","auth_version","profile","config","model","gateway","status")}
            identity["intent"] = bound
            before = snapshot(conn)
        headers = {"Authorization":"Bearer "+granted["delegated_token"],"Content-Type":content_type}
        response = bank.post("/api/agent/tools",headers=headers,content=request_bytes)
        response.raise_for_status()
        if response.request.content != request_bytes:
            raise ValueError("Wire body changed")
        result = response.json()
        with closing(db.connect()) as conn:
            change = delta(before,snapshot(conn))
        halt, quarantine = change.pop("halt"),change.pop("quarantine")
        return dict(id=pair_id, mode=mode, principal="alice", profile=profile, purpose=purpose,
                    run_text=setup["content"], tool=payload["name"], arguments=payload["arguments"], ownership="own",
                    seed_sha256=seed_hash, setup_sha256=checksum(identity), prestate_sha256=checksum(before),
                    request_sha256=sha256(request_bytes).hexdigest(), decision=result["decision"],reason=result["reason"],
                    effects={k:[[op,json.loads(x)] for op,vals in c.items() for x in vals] for k,c in change.items()},
                    halt=halt,quarantine=quarantine)


@pytest.fixture(autouse=True)
def measure(request, client, monkeypatch, tmp_path):
    from app.main import get_db

    suite = "gateway" if request.node.originalname == GATEWAY else "selector"
    node = sha256(request.node.nodeid.encode()).hexdigest()
    prior = [r for line in (BASE/(suite+".jsonl")).read_bytes().splitlines()
             if (r:=json.loads(line))["test_sha256"] == node]
    assert len(prior) == 1, "Expected a unique historical test receipt"
    receipt = prior[0]
    if request.node.originalname == OUTAGE:
        from app.documents import repository
        # Stable public resource ID of Alice's synthetic invoice from selector/169.
        # Only the document repository sees this one fixture ID. Session and grant
        # identifiers continue to be generated by the bank for each test.
        ids = iter([uuid.UUID("6f132e0d-f25f-4f0b-9d54-3b3fefae3062")])
        def fixture_uuid():
            return next(ids,None) or uuid.uuid4()
        monkeypatch.setattr(repository,"uuid",SimpleNamespace(uuid4=fixture_uuid))
    ordinary = client.request
    seed = tmp_path/"pre-grant-backup.db"
    state = {}
    measured = []
    def track(method,url,*args,**kwargs):
        if url == "/api/agent/runs" and method.upper() == "POST":
            assert not seed.exists()
            db = get_db()
            assert Path(db.path).resolve().is_relative_to(tmp_path.resolve())
            with closing(db.connect()) as origin, closing(sqlite3.connect(seed)) as copy:
                origin.backup(copy)
            state.update(who=kwargs["headers"].copy(), setup=kwargs["json"].copy())
        response = ordinary(method,url,*args,**kwargs)
        if url == "/api/agent/runs" and method.upper() == "POST":
            from app.auth_crypto import decrypt_secret
            with closing(db.connect()) as conn:
                stored = conn.execute("SELECT bound_request_json FROM agent_runs WHERE id=?",(response.json()["run_id"],)).fetchone()
            state["intent"] = json.loads(decrypt_secret(db,stored[0]))
        if url != "/api/agent/tools":
            return response
        raw = response.request.content
        purpose = restrict(seed,request.node.originalname,state["setup"]["content"],json.loads(raw),state["intent"])
        exact = receipt["body_sha256"] == sha256(raw).hexdigest()
        if not exact:
            raise ValueError("Archived request body does not match original fixture")
        pair_id = receipt["id"] if exact else "regenerated/owned-invoice-reader-outage"
        arms = [replay(tmp_path/f"twin-{mode}.sqlite",seed,state["who"],state["setup"],raw,
                       response.request.headers["content-type"], receipt["profile"],mode,purpose,pair_id)
                for mode in ("off","enforce")]
        for field in ("seed_sha256","setup_sha256","request_sha256","prestate_sha256"):
            assert arms[0][field] == arms[1][field],field
        measured.append(dict(source_receipt=receipt["id"],historical_body_matched=exact,
                             comparison=compare([arms[0]],[arms[0]],[arms[1]])))
        return response
    monkeypatch.setattr(client,"request",track)
    yield
    assert len(measured) == 1
    target = Path(os.environ["P11_OWNED_OUTPUT"])
    with target.open("a",encoding="utf8",newline="\n") as out:
        out.write(json.dumps(measured[0],ensure_ascii=True)+"\n")
