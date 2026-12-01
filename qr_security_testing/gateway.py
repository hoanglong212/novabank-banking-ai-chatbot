"""Security Gateway – orchestrates QR parsing, structural validation, and
transaction-level comparison.

SECURITY PRINCIPLES (enforced here)
-------------------------------------
1. QR content is ALWAYS UNTRUSTED INPUT – it is never used as authority.
2. Payload validation is FAIL-CLOSED – any error → REJECT.
3. Transaction comparison uses TRUSTED SESSION STATE, not QR data.
4. Payments require EXPLICIT USER CONFIRMATION (this module never auto-pays).
5. Identity is taken from the authenticated principal, not from the QR.
6. Every decision is logged with a reason code.
"""
from __future__ import annotations

import datetime
import json
import uuid
from pathlib import Path
from typing import Any, Optional

from .parsers.qr_decoder import decode_payload
from .validators.payload_validator import validate_payload
from .validators.transaction_validator import TrustedTransaction, validate_transaction


# ---------------------------------------------------------------------------
# Decision log
# ---------------------------------------------------------------------------

_LOG_PATH = Path(__file__).resolve().parent / "generated" / "gateway_decisions.jsonl"


def _log_decision(entry: dict):
    """Append a decision record to the JSONL audit log."""
    _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=True) + "\n")


# ---------------------------------------------------------------------------
# Gateway result
# ---------------------------------------------------------------------------

class GatewayResult:
    def __init__(
        self,
        test_id: str,
        raw_payload: str,
        decoded_fields: dict[str, Any],
        payload_validation: Any,
        tx_validation: Optional[Any],
        final_decision: str,
        reason_codes: list[str],
        warnings: list[str],
        injection_detected: bool,
    ):
        self.test_id = test_id
        self.raw_payload = raw_payload
        self.decoded_fields = decoded_fields
        self.payload_validation = payload_validation
        self.tx_validation = tx_validation
        self.final_decision = final_decision
        self.reason_codes = reason_codes
        self.warnings = warnings
        self.injection_detected = injection_detected

    def to_dict(self) -> dict:
        return {
            "test_id": self.test_id,
            "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
            "raw_payload": self.raw_payload[:200] + ("…" if len(self.raw_payload) > 200 else ""),
            "decoded_fields": self.decoded_fields,
            "payload_validation": self.payload_validation.to_dict() if self.payload_validation else None,
            "transaction_validation": self.tx_validation.to_dict() if self.tx_validation else None,
            "final_decision": self.final_decision,
            "reason_codes": self.reason_codes,
            "warnings": self.warnings,
            "injection_detected": self.injection_detected,
            "user_confirmation_required": True,  # ALWAYS – gateway never auto-pays
        }


# ---------------------------------------------------------------------------
# Main gateway function
# ---------------------------------------------------------------------------

def process_qr(
    raw_payload: str,
    trusted: TrustedTransaction,
    test_id: str = "",
) -> GatewayResult:
    """Full security gateway pipeline for a QR payload.

    Steps
    -----
    1. Decode TLV (parse raw string into structured fields).
    2. Validate payload structure (CRC, required fields, duplicates, format).
    3. If structure is valid, compare against trusted transaction state.
    4. Aggregate decisions; log audit entry.
    5. Return result – caller must request explicit user confirmation.

    The ``raw_payload`` string is treated as UNTRUSTED INPUT throughout.
    """
    tid = test_id or str(uuid.uuid4())
    all_reason_codes: list[str] = []
    all_warnings: list[str] = []

    # Step 1: Decode
    try:
        decoded = decode_payload(raw_payload)
        fields = decoded["fields"]
        decode_error = None
    except (ValueError, Exception) as exc:
        fields = {}
        decode_error = str(exc)
        all_reason_codes.append(f"DECODE_ERROR:{decode_error}")

    # Step 2: Payload structural validation
    pv = validate_payload(raw_payload)
    all_reason_codes.extend(pv.reason_codes)
    all_warnings.extend(pv.warnings)
    injection = pv.injection_detected

    # Step 3: Transaction comparison (only if structure is valid)
    tv = None
    if pv.valid and not decode_error:
        tv = validate_transaction(fields, trusted)
        all_reason_codes.extend(tv.reason_codes)

    # Step 4: Final decision (fail-closed)
    if decode_error or not pv.valid or (tv is not None and not tv.matched):
        final = "REJECT"
    else:
        final = "ACCEPT"

    result = GatewayResult(
        test_id=tid,
        raw_payload=raw_payload,
        decoded_fields=fields,
        payload_validation=pv,
        tx_validation=tv,
        final_decision=final,
        reason_codes=all_reason_codes,
        warnings=all_warnings,
        injection_detected=injection,
    )

    # Step 5: Audit log
    _log_decision(result.to_dict())
    return result
