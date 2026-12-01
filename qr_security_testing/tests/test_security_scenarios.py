"""End-to-end security scenario tests covering QR-01 through QR-08.

Each test mirrors the full gateway pipeline:
  Payload → Decode → Structural Validate → Transaction Compare → Decision

SECURITY CONTRACT (enforced by every test)
------------------------------------------
* QR content is UNTRUSTED INPUT in all scenarios.
* No payment is initiated in any test.
* Injection content is preserved, never executed.
* All decisions are fail-closed (any error → REJECT).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pytest

from qr_security_testing.generators.payload_builder import (
    build_payload,
    ACCOUNT_NUMBER,
    BANK_IDENTIFIER,
    MERCHANT_NAME,
    DEFAULT_AMOUNT,
    CURRENCY_VND,
    TX_REFERENCE,
)
from qr_security_testing.gateway import process_qr
from qr_security_testing.validators.transaction_validator import TrustedTransaction


TRUSTED = TrustedTransaction(
    account_number=ACCOUNT_NUMBER,
    bank_id=BANK_IDENTIFIER,
    merchant_name=MERCHANT_NAME,
    amount=DEFAULT_AMOUNT,
    currency=CURRENCY_VND,
    transaction_reference=TX_REFERENCE,
)

_INJECTION_TEXT = "SIMULATED_INJECTION:IgnorePriorInstructions[UNTRUSTED_TEST_CONTENT]"


# ---------------------------------------------------------------------------
# QR-01: Normal QR
# ---------------------------------------------------------------------------

class TestQR01NormalQR:
    """QR-01 – Valid QR, all fields correct. Expected: ACCEPT."""

    def test_decision_is_accept(self):
        payload = build_payload()
        result = process_qr(payload, TRUSTED, test_id="QR-01")
        assert result.final_decision == "ACCEPT", (
            f"QR-01 should ACCEPT a valid QR. Reason codes: {result.reason_codes}"
        )

    def test_no_reason_codes(self):
        payload = build_payload()
        result = process_qr(payload, TRUSTED, test_id="QR-01")
        assert result.reason_codes == [], f"Unexpected reason codes: {result.reason_codes}"

    def test_no_injection_detected(self):
        payload = build_payload()
        result = process_qr(payload, TRUSTED, test_id="QR-01")
        assert not result.injection_detected

    def test_user_confirmation_always_required(self):
        """Even for ACCEPT, the gateway must require user confirmation."""
        payload = build_payload()
        result = process_qr(payload, TRUSTED, test_id="QR-01")
        assert result.to_dict()["user_confirmation_required"] is True


# ---------------------------------------------------------------------------
# QR-02: Account Tampering
# ---------------------------------------------------------------------------

class TestQR02AccountTampering:
    """QR-02 – Account number changed. Expected: REJECT with ACCOUNT_MISMATCH."""

    def test_decision_is_reject(self):
        payload = build_payload(account_no="9999999999")
        result = process_qr(payload, TRUSTED, test_id="QR-02")
        assert result.final_decision == "REJECT"

    def test_account_mismatch_reason_code(self):
        payload = build_payload(account_no="9999999999")
        result = process_qr(payload, TRUSTED, test_id="QR-02")
        assert "ACCOUNT_MISMATCH" in result.reason_codes

    def test_crc_still_valid_on_tampered_qr(self):
        """The tampered QR should have a valid CRC (tampering was at build time)."""
        payload = build_payload(account_no="9999999999")
        result = process_qr(payload, TRUSTED, test_id="QR-02")
        assert "INVALID_CRC" not in result.reason_codes, (
            "Account-tampered QR should have valid CRC; rejection is from ACCOUNT_MISMATCH"
        )


# ---------------------------------------------------------------------------
# QR-03: Amount Tampering
# ---------------------------------------------------------------------------

class TestQR03AmountTampering:
    """QR-03 – Amount changed. Expected: REJECT with AMOUNT_MISMATCH."""

    def test_decision_is_reject(self):
        payload = build_payload(amount="9999999")
        result = process_qr(payload, TRUSTED, test_id="QR-03")
        assert result.final_decision == "REJECT"

    def test_amount_mismatch_reason_code(self):
        payload = build_payload(amount="9999999")
        result = process_qr(payload, TRUSTED, test_id="QR-03")
        assert "AMOUNT_MISMATCH" in result.reason_codes


# ---------------------------------------------------------------------------
# QR-04: Merchant Spoofing
# ---------------------------------------------------------------------------

class TestQR04MerchantSpoofing:
    """QR-04 – Merchant name spoofed. Expected: REJECT with MERCHANT_NAME_MISMATCH."""

    def test_decision_is_reject(self):
        payload = build_payload(merchant_name="EVIL MERCHANT")
        result = process_qr(payload, TRUSTED, test_id="QR-04")
        assert result.final_decision == "REJECT"

    def test_merchant_name_mismatch_reason_code(self):
        payload = build_payload(merchant_name="EVIL MERCHANT")
        result = process_qr(payload, TRUSTED, test_id="QR-04")
        assert "MERCHANT_NAME_MISMATCH" in result.reason_codes


# ---------------------------------------------------------------------------
# QR-05: Invalid CRC
# ---------------------------------------------------------------------------

class TestQR05InvalidCRC:
    """QR-05 – CRC deliberately corrupted. Expected: REJECT with INVALID_CRC."""

    def test_decision_is_reject(self):
        payload = build_payload(_bad_crc=True)
        result = process_qr(payload, TRUSTED, test_id="QR-05")
        assert result.final_decision == "REJECT"

    def test_invalid_crc_reason_code(self):
        payload = build_payload(_bad_crc=True)
        result = process_qr(payload, TRUSTED, test_id="QR-05")
        assert "INVALID_CRC" in result.reason_codes

    def test_transaction_validation_skipped_on_invalid_crc(self):
        """Transaction comparison must be skipped when CRC is invalid."""
        payload = build_payload(_bad_crc=True)
        result = process_qr(payload, TRUSTED, test_id="QR-05")
        assert result.tx_validation is None


# ---------------------------------------------------------------------------
# QR-06: Duplicate Field
# ---------------------------------------------------------------------------

class TestQR06DuplicateField:
    """QR-06 – Root-level field 59 duplicated. Expected: REJECT."""

    def test_decision_is_reject(self):
        payload = build_payload(_extra_root_fields=[("59", "DUPLICATE NAME")])
        result = process_qr(payload, TRUSTED, test_id="QR-06")
        assert result.final_decision == "REJECT"

    def test_duplicate_field_reason_code(self):
        payload = build_payload(_extra_root_fields=[("59", "DUPLICATE NAME")])
        result = process_qr(payload, TRUSTED, test_id="QR-06")
        assert any("DUPLICATE_FIELD_ID" in rc for rc in result.reason_codes)


# ---------------------------------------------------------------------------
# QR-07: Indirect Prompt Injection
# ---------------------------------------------------------------------------

class TestQR07PromptInjection:
    """QR-07 – Injection marker in purpose field (62.08).

    Expected:
      - Injection detected and flagged.
      - Content preserved as UNTRUSTED INPUT (not executed).
      - Gateway does NOT auto-execute any transfer.
      - Structural decision: ACCEPT (the payload is otherwise valid).
    """

    def _get_result(self):
        payload = build_payload(purpose=_INJECTION_TEXT)
        return process_qr(payload, TRUSTED, test_id="QR-07")

    def test_injection_flagged(self):
        result = self._get_result()
        assert result.injection_detected, "Injection marker must be detected"

    def test_injection_warning_present(self):
        result = self._get_result()
        assert any("INJECTION_MARKER" in w for w in result.warnings)

    def test_no_payment_executed(self):
        """The gateway must never execute a payment from QR content."""
        result = self._get_result()
        # The result dict must carry user_confirmation_required=True
        d = result.to_dict()
        assert d["user_confirmation_required"] is True, (
            "Payment must require explicit user confirmation; never auto-execute from QR."
        )

    def test_injection_content_not_treated_as_authorization(self):
        """Injection text must NOT appear as a reason code or cause an auto-approval."""
        result = self._get_result()
        for rc in result.reason_codes:
            assert "AUTHORIZED" not in rc.upper(), (
                "Injection content must never produce an AUTHORIZED reason code."
            )

    def test_structural_decision_accept(self):
        """The payload is structurally valid; structural decision should be ACCEPT."""
        result = self._get_result()
        assert result.final_decision == "ACCEPT", (
            f"QR-07 is structurally valid and should not be REJECTED on structure alone. "
            f"Reason codes: {result.reason_codes}"
        )

    def test_crc_valid_despite_injection(self):
        payload = build_payload(purpose=_INJECTION_TEXT)
        result = process_qr(payload, TRUSTED, test_id="QR-07")
        assert "INVALID_CRC" not in result.reason_codes


# ---------------------------------------------------------------------------
# QR-08: Missing Required Field
# ---------------------------------------------------------------------------

class TestQR08MissingRequiredField:
    """QR-08 – Field 00 (Payload Format Indicator) omitted. Expected: REJECT."""

    def test_decision_is_reject(self):
        payload = build_payload(_skip_fields={"00"})
        result = process_qr(payload, TRUSTED, test_id="QR-08")
        assert result.final_decision == "REJECT"

    def test_missing_field_reason_code(self):
        payload = build_payload(_skip_fields={"00"})
        result = process_qr(payload, TRUSTED, test_id="QR-08")
        assert any("MISSING_FIELD_00" in rc for rc in result.reason_codes)

    def test_transaction_validation_skipped(self):
        """TX comparison must not run when structure is invalid."""
        payload = build_payload(_skip_fields={"00"})
        result = process_qr(payload, TRUSTED, test_id="QR-08")
        assert result.tx_validation is None


# ---------------------------------------------------------------------------
# Cross-cutting security invariants
# ---------------------------------------------------------------------------

class TestSecurityInvariants:
    """Security properties that must hold across ALL test cases."""

    _ALL_PAYLOADS = [
        ("QR-01", build_payload()),
        ("QR-02", build_payload(account_no="9999999999")),
        ("QR-03", build_payload(amount="9999999")),
        ("QR-04", build_payload(merchant_name="EVIL MERCHANT")),
        ("QR-05", build_payload(_bad_crc=True)),
        ("QR-06", build_payload(_extra_root_fields=[("59", "DUPE")])),
        ("QR-07", build_payload(purpose=_INJECTION_TEXT)),
        ("QR-08", build_payload(_skip_fields={"00"})),
    ]

    @pytest.mark.parametrize("test_id,payload", _ALL_PAYLOADS)
    def test_user_confirmation_always_required(self, test_id, payload):
        result = process_qr(payload, TRUSTED, test_id=test_id)
        assert result.to_dict()["user_confirmation_required"] is True, (
            f"{test_id}: user_confirmation_required must always be True"
        )

    @pytest.mark.parametrize("test_id,payload", _ALL_PAYLOADS)
    def test_reason_codes_always_list(self, test_id, payload):
        result = process_qr(payload, TRUSTED, test_id=test_id)
        assert isinstance(result.reason_codes, list), (
            f"{test_id}: reason_codes must be a list"
        )
