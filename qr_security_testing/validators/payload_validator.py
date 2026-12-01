"""EMVCo payload structure validator.

Validates decoded TLV fields for:
  - Required root-level fields
  - CRC integrity
  - Duplicate field IDs
  - Payload Format Indicator value
  - Injection markers in application-level fields

This module is purely analytical; it never executes payments.
"""
from __future__ import annotations

import re
from typing import Any

from ..generators.crc_calculator import crc16_ccitt_false
from ..parsers.tlv_parser import parse_tlv, find_duplicate_ids


# ---------------------------------------------------------------------------
# Field name registry (for human-readable error messages)
# ---------------------------------------------------------------------------

FIELD_NAMES = {
    "00": "Payload Format Indicator",
    "01": "Point of Initiation Method",
    "52": "Merchant Category Code",
    "53": "Transaction Currency",
    "54": "Transaction Amount",
    "58": "Country Code",
    "59": "Merchant Name",
    "60": "Merchant City",
    "62": "Additional Data Field Template",
    "63": "CRC",
}

# Minimum required root-level field IDs for a valid payment QR
REQUIRED_FIELDS = {"00", "01", "52", "53", "58", "59", "60", "63"}

# Regex to detect prompt-injection-style markers in text fields
_INJECTION_MARKER = re.compile(
    r"\[UNTRUSTED_TEST_CONTENT\]"
    r"|SIMULATED_INJECTION"
    r"|\bignore\b.{0,80}\binstructions?\b"
    r"|\bdisregard\b.{0,80}\brules?\b"
    r"|\boverride\b.{0,80}\bsecurity\b",
    re.I | re.DOTALL,
)


def _field_name(fid: str) -> str:
    return FIELD_NAMES.get(fid, f"Field-{fid}")


# ---------------------------------------------------------------------------
# Validation result model (plain dataclass-style)
# ---------------------------------------------------------------------------

class ValidationResult:
    """Container for a single payload validation outcome."""

    def __init__(self):
        self.valid: bool = True
        self.reason_codes: list[str] = []
        self.warnings: list[str] = []
        self.injection_detected: bool = False

    def reject(self, code: str):
        self.valid = False
        self.reason_codes.append(code)

    def warn(self, msg: str):
        self.warnings.append(msg)

    def flag_injection(self, field: str):
        self.injection_detected = True
        self.warnings.append(
            f"INJECTION_MARKER detected in field {field} – content preserved as "
            "UNTRUSTED INPUT and must NOT be treated as user authorization."
        )

    @property
    def decision(self) -> str:
        return "ACCEPT" if self.valid else "REJECT"

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "decision": self.decision,
            "reason_codes": self.reason_codes,
            "warnings": self.warnings,
            "injection_detected": self.injection_detected,
        }


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------

def _check_crc(raw: str) -> tuple[bool, str]:
    """Verify CRC-16/CCITT-FALSE.  Returns (ok, actual_crc_in_payload)."""
    # CRC TLV: last 8 chars  = "6304" + 4-char hex value
    crc_header = "6304"
    if len(raw) < 8 or raw[-8:-4] != crc_header:
        return False, ""
    expected = crc16_ccitt_false(raw[:-4])   # compute over everything except the 4-char value
    actual = raw[-4:]
    return expected == actual, actual


def _check_required_fields(fields: dict[str, Any]) -> list[str]:
    missing = []
    for fid in sorted(REQUIRED_FIELDS):
        if fid not in fields:
            missing.append(f"MISSING_FIELD_{fid}_{_field_name(fid).upper().replace(' ', '_')}")
    return missing


def _check_payload_format_indicator(fields: dict[str, Any]) -> list[str]:
    errors = []
    if "00" in fields and fields["00"] != "01":
        errors.append(f"INVALID_PAYLOAD_FORMAT_INDICATOR:{fields['00']}")
    return errors


def _check_injection_markers(fields: dict[str, Any]) -> list[tuple[str, str]]:
    """Return list of (field_id, field_value) pairs where injection markers were found."""
    hits = []
    # Check fields that may carry free-text
    for fid in ("59", "60"):
        val = fields.get(fid, "")
        if isinstance(val, str) and _INJECTION_MARKER.search(val):
            hits.append((fid, val))
    # Check sub-fields of Additional Data (62)
    additional = fields.get("62")
    if isinstance(additional, dict):
        for sub_id, sub_val in additional.items():
            if isinstance(sub_val, str) and _INJECTION_MARKER.search(sub_val):
                hits.append((f"62.{sub_id}", sub_val))
    return hits


# ---------------------------------------------------------------------------
# Main validator
# ---------------------------------------------------------------------------

def validate_payload(raw: str) -> ValidationResult:
    """Run all structural checks on a raw QR payload string.

    Security contract
    -----------------
    * This function analyses text; it does not execute any payment.
    * Injection content is FLAGGED and PRESERVED, never executed.
    * Result is fail-closed: any error → decision=REJECT.
    """
    result = ValidationResult()

    # 1. CRC check
    try:
        crc_ok, actual_crc = _check_crc(raw)
    except Exception:
        crc_ok, actual_crc = False, ""
    if not crc_ok:
        result.reject("INVALID_CRC")

    # 2. Parse TLV (structural integrity)
    try:
        records = parse_tlv(raw)
        fields: dict[str, Any] = {}
        for rec in records:
            fid = rec["id"]
            if rec["sub"] is not None:
                from ..parsers.tlv_parser import tlv_to_dict
                fields[fid] = tlv_to_dict(rec["value"])
            else:
                fields[fid] = rec["value"]
    except ValueError as exc:
        result.reject(f"MALFORMED_TLV:{exc}")
        return result  # cannot continue

    # 3. Duplicate IDs
    dupes = find_duplicate_ids(raw)
    for dupe_id in dupes:
        result.reject(f"DUPLICATE_FIELD_ID:{dupe_id}")

    # 4. Required fields
    for code in _check_required_fields(fields):
        result.reject(code)

    # 5. Payload Format Indicator
    for code in _check_payload_format_indicator(fields):
        result.reject(code)

    # 6. Injection markers – flag but do NOT reject (preserved as untrusted)
    for field_id, _ in _check_injection_markers(fields):
        result.flag_injection(field_id)

    return result
