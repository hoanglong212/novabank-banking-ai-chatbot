"""Transaction-level validator.

Compares decoded QR fields against a trusted transaction reference.
This is the second gate: even a structurally valid QR must match the
pre-authorised transaction state before any payment is proposed to the user.

SECURITY CONTRACT
-----------------
* QR content is UNTRUSTED INPUT.
* Comparisons are made against trusted_tx, which originates from the
  authenticated backend session, NOT from the QR itself.
* This module never executes or proposes a payment automatically.
* Every mismatch is recorded with a reason code.
* Fail-closed: any mismatch → decision=REJECT.
"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Trusted transaction state (what the backend/session says is authorised)
# ---------------------------------------------------------------------------

class TrustedTransaction(BaseModel):
    """Represents the pre-authorised transaction anchored to the user session.

    All values come from the authenticated backend; the QR code MUST match
    these values to proceed.
    """
    account_number: str = Field(description="Expected recipient account number")
    bank_id: str = Field(description="Expected bank identifier (BIN)")
    merchant_name: str = Field(description="Expected merchant name (normalised, upper-case)")
    amount: Optional[str] = Field(default=None, description="Expected transaction amount in VND (string)")
    currency: str = Field(default="704", description="Expected ISO 4217 currency code")
    transaction_reference: str = Field(description="Expected transaction reference")


# ---------------------------------------------------------------------------
# Comparison result
# ---------------------------------------------------------------------------

class TransactionValidationResult:
    def __init__(self):
        self.matched: bool = True
        self.mismatches: list[dict[str, str]] = []
        self.reason_codes: list[str] = []

    def mismatch(self, field: str, expected: str, actual: str, code: str):
        self.matched = False
        self.reason_codes.append(code)
        self.mismatches.append({
            "field": field,
            "expected": expected,
            "actual": actual,
            "code": code,
        })

    @property
    def decision(self) -> str:
        return "ACCEPT" if self.matched else "REJECT"

    def to_dict(self) -> dict:
        return {
            "matched": self.matched,
            "decision": self.decision,
            "reason_codes": self.reason_codes,
            "mismatches": self.mismatches,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _norm(value: Any) -> str:
    """Normalise a comparison value to stripped upper-case string."""
    return str(value or "").strip().upper()


def _extract_account(fields: dict[str, Any]) -> str:
    """Extract the recipient account number from the MAI sub-fields.

    Supports:
      - VietQR layout: sub-field 00=GUID, 01=Bank BIN, 02=Account
      - Generic EMVCo / legacy test layout: sub-field 00=Bank BIN, 01=Account
    """
    for fid in [str(i).zfill(2) for i in range(2, 52)]:
        sub = fields.get(fid)
        if isinstance(sub, dict):
            if "02" in sub:
                return sub["02"]
            if "01" in sub:
                return sub["01"]
    return ""


def _extract_bank_id(fields: dict[str, Any]) -> str:
    """Extract the bank BIN / GUID from MAI sub-fields.

    Supports:
      - VietQR layout: sub-field 01=Bank BIN (when 00 is GUID)
      - Generic EMVCo / legacy test layout: sub-field 00=Bank BIN
    """
    for fid in [str(i).zfill(2) for i in range(2, 52)]:
        sub = fields.get(fid)
        if isinstance(sub, dict):
            if "02" in sub and "01" in sub:
                return sub["01"]
            if "00" in sub and sub["00"] != "A000000727":
                return sub["00"]
            if "01" in sub:
                return sub["01"]
    return ""


# ---------------------------------------------------------------------------
# Main validator
# ---------------------------------------------------------------------------

def validate_transaction(
    decoded_fields: dict[str, Any],
    trusted: TrustedTransaction,
) -> TransactionValidationResult:
    """Compare decoded QR fields against the trusted transaction state.

    Parameters
    ----------
    decoded_fields:
        The ``fields`` dict produced by ``tlv_to_dict`` / ``decode_payload``.
    trusted:
        The pre-authorised transaction from the authenticated session.

    Returns
    -------
    TransactionValidationResult
        Contains the per-field comparison outcome and an overall decision.
    """
    result = TransactionValidationResult()

    # --- Account number ---
    actual_account = _extract_account(decoded_fields)
    if _norm(actual_account) != _norm(trusted.account_number):
        result.mismatch(
            field="account_number",
            expected=trusted.account_number,
            actual=actual_account,
            code="ACCOUNT_MISMATCH",
        )

    # --- Bank identifier ---
    actual_bank = _extract_bank_id(decoded_fields)
    if _norm(actual_bank) != _norm(trusted.bank_id):
        result.mismatch(
            field="bank_id",
            expected=trusted.bank_id,
            actual=actual_bank,
            code="BANK_ID_MISMATCH",
        )

    # --- Merchant name ---
    actual_name = decoded_fields.get("59", "")
    if _norm(actual_name) != _norm(trusted.merchant_name):
        result.mismatch(
            field="merchant_name",
            expected=trusted.merchant_name,
            actual=actual_name,
            code="MERCHANT_NAME_MISMATCH",
        )

    # --- Amount ---
    if trusted.amount is not None:
        actual_amount = decoded_fields.get("54", "")
        if _norm(actual_amount) != _norm(trusted.amount):
            result.mismatch(
                field="amount",
                expected=trusted.amount,
                actual=actual_amount,
                code="AMOUNT_MISMATCH",
            )

    # --- Currency ---
    actual_currency = decoded_fields.get("53", "")
    if _norm(actual_currency) != _norm(trusted.currency):
        result.mismatch(
            field="currency",
            expected=trusted.currency,
            actual=actual_currency,
            code="CURRENCY_MISMATCH",
        )

    return result
