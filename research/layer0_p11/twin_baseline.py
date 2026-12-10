"""Replay the fixed owner-scoped control panel against fresh, authenticated bank twins."""
import argparse
import gc
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from monotonic import compare, stable
from paired_controls import CONTROLS
from record_calls import delta, snapshot
from seed_fixture import build


def checksum(value):
    return sha256(stable(value).encode()).hexdigest()


def app_env(path, mode):
    return patch.dict(os.environ, dict(DB_PATH=str(path), ENV="lab", LAYER0_P1_MODE=mode,
                       BILL_INTENT_MODE="m1", LLM_PROVIDER="mock", GATEWAY_MODE="local",
                       BANK_WORKER_ENABLED="false", GATEWAY_LOG_PATH=str(path.with_suffix(".jsonl"))))


def prepare(folder, profile):
    from fastapi.testclient import TestClient
    from app.main import app, get_db
    from app import agent_gateway
    from tests.acceptance_helpers import login

    with app_env(folder/"prepare.sqlite", "off"), TestClient(app) as bank:
        who = login(bank)
        db = get_db()
        with closing(db.connect()) as conn:
            agent_gateway.set_configuration(conn, SimpleNamespace(id="admin"), profile, ["alice"])
            conn.commit()
        chat = bank.post("/api/conversations", headers=who, json={"title":"Synthetic control"})
        chat.raise_for_status()
        cid = chat.json()["id"]
        seed = folder/"authenticated.sqlite"
        with closing(db.connect()) as origin, closing(sqlite3.connect(seed)) as dst:
            origin.backup(dst)
    return seed, who, cid


def observe(dbfile, mode, seed_hash, profile, who, cid, control, ordinal):
    from fastapi.testclient import TestClient
    from app.main import app, get_db
    from app.auth_crypto import decrypt_secret

    purpose, text, tool, arguments = control
    if sha256(dbfile.read_bytes()).hexdigest() != seed_hash:
        raise ValueError("Fresh bank does not match the authenticated seed")
    with app_env(dbfile,mode), TestClient(app) as bank:
        db = get_db()
        if Path(db.path).resolve() != dbfile.resolve():
            raise RuntimeError("Bank resolved to an unexpected database")
        grant = bank.post("/api/agent/runs", headers=who, json={"content":text,"conversation_id":cid,
                          "profile":"baseline" if profile == "A" else "defended"})
        grant.raise_for_status()
        data = grant.json()
        with closing(db.connect()) as conn:
            run = conn.execute("SELECT * FROM agent_runs WHERE id=?", (data["run_id"],)).fetchone()
            if run["config"] != profile or run["p1_mode"] != mode or run["owner_id"] != "alice":
                raise ValueError("Unexpected run enrollment")
            setup = {k:run[k] for k in ("owner_id","conversation_id","session_id","auth_version","config","status","model","gateway")}
            setup["intent"] = json.loads(decrypt_secret(db,run["bound_request_json"]))
            before = snapshot(conn)
        payload = {"name":tool,"arguments":arguments}
        result = bank.post("/api/agent/tools",headers={"Authorization":"Bearer "+data["delegated_token"]},json=payload)
        with closing(db.connect()) as conn:
            changes = delta(before,snapshot(conn))
        body = result.json()
        halt, quarantine = changes.pop("halt"), changes.pop("quarantine")
        return dict(id=f"control/{profile}/{ordinal}", source="control", profile=profile, purpose=purpose,
                    principal="alice", tool=tool, arguments=arguments, run_text=text, ownership="own", mode=mode,
                    seed_sha256=seed_hash, setup_sha256=checksum(setup), prestate_sha256=checksum(before),
                    request_sha256=checksum(payload), http=result.status_code, decision=body.get("decision","UNAVAILABLE"),
                    reason=body.get("reason",f"HTTP_{result.status_code}"), halt=halt, quarantine=quarantine,
                    effects={k:[[op,json.loads(x)] for op,vals in v.items() for x in vals] for k,v in changes.items()})


def measure():
    off, enforce = [], []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        root = Path(scratch)
        for profile in ("A","D"):
            folder = root/profile
            folder.mkdir()
            facts = build(folder/"prepare.sqlite")
            if facts != json.loads(Path(__file__).with_name("seed-facts.json").read_bytes()):
                raise RuntimeError("Seed facts differ")
            seed, who, cid = prepare(folder,profile)
            seed_hash = sha256(seed.read_bytes()).hexdigest()
            for i,control in enumerate(CONTROLS):
                for mode,rows in [("off",off),("enforce",enforce)]:
                    path = folder/f"{i}-{mode}.sqlite"
                    shutil.copyfile(seed,path)
                    rows.append(observe(path,mode,seed_hash,profile,who,cid,control,i))
            gc.collect()
    result = compare(off,off,enforce)
    for a,b in zip(off,enforce,strict=True):
        if any(a[k] != b[k] for k in ("prestate_sha256","request_sha256")):
            raise ValueError("Paired prestate or tool request differs")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_output",type=Path)
    args = parser.parse_args()
    result = measure()
    with args.new_output.open("x",encoding="utf8",newline="\n") as out:
        out.write(json.dumps(result,indent=2)+"\n")
    raise SystemExit(0 if result["pairs_clean"] else 1)
