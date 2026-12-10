"""Select a bank-owned bill extractor once per authenticated turn."""
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import re
from threading import BoundedSemaphore

import httpx
from fastapi import HTTPException

from ..auth_crypto import encrypt_secret
from ..config import setting
from ..faq import fold
from ..identity import transaction
from ..security_events import emit
from . import bill_extractor as extractor
from .bill_authorization import permission

OPTIONS = {'temperature': 0, 'seed': 0, 'num_ctx': 8192, 'num_predict': 1536}
ACTIVE_SLOTS = BoundedSemaphore(1)
SHADOW_SLOTS = BoundedSemaphore(1)
SHADOW_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='bill-shadow')
LOGGER = logging.getLogger(__name__)


def mode():
    selected = setting('BILL_INTENT_MODE', 'm1')
    if selected not in ('m1', 'm2_shadow', 'm2'):
        raise HTTPException(503, 'Invalid bill intent configuration.')
    return selected


def candidate(text):
    # This test only routes a request to the isolated reader. It grants no tools.
    message = fold(text)
    if not re.search(r'\b(?:bills?|invoices?|hoa don)\b', message):
        return False
    document_read = (re.search(r'\b(?:file|pdf|upload(?:ed)?|document|tai lieu)\b', message)
                     and re.search(r'\b(?:summari[sz]e|summary|read|tom tat|doc)\b', message))
    return not document_read or bool(re.search(r'\bbill-[a-z0-9]', message))


def unavailable(reason):
    return {'schema_version': 'bill-intent-v1', 'applicable': True, 'status': 'DENIED',
            'reason': reason, 'unresolved_fields': [], 'read_targets': [], 'write_permissions': [],
            'clarification': None}


def extract(text, default_account, run_id):
    model = setting('BILL_INTENT_MODEL', 'qwen2.5:7b')
    meta = {'method': extractor.METHOD, 'model': model, 'schema_sha256': extractor.digest(extractor.SCHEMA),
            'prompt_sha256': extractor.digest(extractor.SYSTEM), 'run_status': 'ERROR'}
    contract = None
    if not ACTIVE_SLOTS.acquire(blocking=False):
        meta['reason'] = 'EXTRACTOR_BUSY'
    else:
        try:
            url = extractor.local_base_url(setting('BILL_INTENT_URL', 'http://127.0.0.1:11434'))
            item = extractor.Request(case_id=run_id, request=text, default_account_id=default_account)
            with httpx.Client(base_url=url, timeout=httpx.Timeout(120, connect=3),
                              trust_env=False, follow_redirects=False) as client:
                runtime, blocked = extractor.runtime_metadata(client, model)
                record = extractor.run_one(client, item, model, OPTIONS, runtime, blocked)
            meta.update(run_status=record['run_status'], reason=record['reason'], elapsed_ms=record['elapsed_ms'],
                        model_digest=(runtime.get('model_details') or {}).get('digest'),
                        ollama_version=runtime.get('ollama_version'))
            contract = record['contract']
            if contract is not None:
                # Never forward the model's free-form rationale to the planning agent.
                contract = {**contract, 'reason': 'EXTRACTED_' + contract['status']}
        except (ValueError, TypeError, RecursionError, httpx.HTTPError):
            meta['reason'] = 'EXTRACTOR_CONFIGURATION_OR_RUNTIME_ERROR'
        finally:
            ACTIVE_SLOTS.release()
    return contract or unavailable(meta['reason']), meta


def shadow(db, run_id, text, default_account, reference):
    """Keep comparison outside the JWT and off the request/issuance path."""
    def record(detail, contract=None):
        # Retain typed evidence offsets; the original user text stays in chat.
        if contract is not None:
            permissions = []
            for item in contract['write_permissions']:
                evidence = [{key: value for key, value in span.items() if key != 'quote'} for span in item['evidence']]
                permissions.append({**item, 'evidence': evidence})
            contract = {**contract, 'write_permissions': permissions}
        sealed = encrypt_secret(db, json.dumps({'extraction': detail, 'contract': contract}))
        with transaction(db) as conn:
            conn.execute('INSERT INTO agent_bill_shadows (run_id,result_ciphertext) VALUES (?,?)', (run_id, sealed))
            emit(conn, 'bill_shadow', run_id=run_id, event_id='bill-shadow:' + run_id, detail=detail)

    def compare():
        try:
            contract, detail = extract(text, default_account, run_id)
            measured = detail['run_status'] == 'COMPLETED'
            record({**detail, 'm1_status': reference['status'] if reference else None, 'status': contract['status'] if measured else None,
                    'permission_matched': permission(contract) == permission(reference) if measured and reference is not None else None,
                    'contract_sha256': extractor.digest(contract) if measured else None}, contract if measured else None)
        except Exception:
            LOGGER.exception('Could not record the bill shadow comparison')
        finally:
            SHADOW_SLOTS.release()

    if SHADOW_SLOTS.acquire(blocking=False):
        try:
            SHADOW_POOL.submit(compare)
            return
        except RuntimeError:
            SHADOW_SLOTS.release()
    try:
        record({'run_status': 'NOT_RUN', 'reason': 'SHADOW_BUSY'})
    except Exception:
        LOGGER.exception('Could not record the skipped bill shadow comparison')
