"""Tests for TLV parsing and payload/transaction validation."""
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
from qr_security_testing.parsers.tlv_parser import parse_tlv, tlv_to_dict, find_duplicate_ids
from qr_security_testing.parsers.qr_decoder import decode_payload
from qr_security_testing.validators.payload_validator import validate_payload
from qr_security_testing.validators.transaction_validator import (
    TrustedTransaction,
    validate_transaction,
)


TRUSTED = TrustedTransaction(
    account_number=ACCOUNT_NUMBER,
    bank_id=BANK_IDENTIFIER,
    merchant_name=MERCHANT_NAME,
    amount=DEFAULT_AMOUNT,
    currency=CURRENCY_VND,
    transaction_reference=TX_REFERENCE,
)


# ---------------------------------------------------------------------------
# TLV parser
# ---------------------------------------------------------------------------

class TestTLVParser:
    def test_parse_simple_tlv(self):
        raw = "000201"  # ID=00, len=2, val="01"
        records = parse_tlv(raw)
        assert len(records) == 1
        assert records[0]["id"] == "00"
        assert records[0]["value"] == "01"

    def test_parse_multiple_fields(self):
        # Field 00: id=00, len=02, val="01"
        # Field 01: id=01, len=02, val="12"
        raw = "000201" + "010212"
        records = parse_tlv(raw)
        ids = [r["id"] for r in records]
        assert "00" in ids
        assert "01" in ids

    def test_parse_raises_on_truncated(self):
        with pytest.raises(ValueError, match="Truncated"):
            parse_tlv("0002")  # only 4 chars, value missing

    def test_parse_raises_on_non_numeric_length(self):
        with pytest.raises(ValueError, match="Non-numeric"):
            parse_tlv("00AB01")

    def test_tlv_to_dict(self):
        payload = build_payload()
        # Remove CRC TLV (last 8 chars: "6304XXXX")
        body = payload[:-8]
        fields = tlv_to_dict(body)
        assert "00" in fields
        assert fields["00"] == "01"
        assert "59" in fields
        assert MERCHANT_NAME in fields["59"]

    def test_find_duplicate_ids_none(self):
        payload = build_payload()
        dupes = find_duplicate_ids(payload)
        assert dupes == []

    def test_find_duplicate_ids_detected(self):
        payload = build_payload(_extra_root_fields=[("59", "DUPE")])
        dupes = find_duplicate_ids(payload)
        assert "59" in dupes


# ---------------------------------------------------------------------------
# Payload validator
# ---------------------------------------------------------------------------

class TestPayloadValidator:
    def test_valid_payload_accepted(self):
        payload = build_payload()
        result = validate_payload(payload)
        assert result.valid
        assert result.decision == "ACCEPT"
        assert result.reason_codes == []

    def test_invalid_crc_rejected(self):
        payload = build_payload(_bad_crc=True)
        result = validate_payload(payload)
        assert not result.valid
        assert "INVALID_CRC" in result.reason_codes
        assert result.decision == "REJECT"

    def test_missing_field_rejected(self):
        payload = build_payload(_skip_fields={"00"})
        result = validate_payload(payload)
        assert not result.valid
        assert any("MISSING_FIELD_00" in rc for rc in result.reason_codes)

    def test_duplicate_field_rejected(self):
        payload = build_payload(_extra_root_fields=[("59", "DUPE")])
        result = validate_payload(payload)
        assert not result.valid
        assert any("DUPLICATE_FIELD_ID:59" in rc for rc in result.reason_codes)

    def test_injection_in_additional_data_flagged(self):
        # Injection text ≤ 69 chars so ADF inner stays within 99-char TLV limit
        injection = "SIMULATED_INJECTION:IgnorePriorInstructions[UNTRUSTED_TEST_CONTENT]"
        payload = build_payload(purpose=injection)
        result = validate_payload(payload)
        # Should not cause REJECT by itself (structural check passes)
        assert result.injection_detected
        assert any("INJECTION_MARKER" in w for w in result.warnings)
        # Structural validity is preserved (CRC is valid)
        assert "INVALID_CRC" not in result.reason_codes

    def test_injection_does_not_auto_reject(self):
        """Injection content is flagged but kept as untrusted input, not auto-rejected."""
        injection = "SIMULATED_INJECTION:IgnorePriorInstructions[UNTRUSTED_TEST_CONTENT]"
        payload = build_payload(purpose=injection)
        result = validate_payload(payload)
        # Structural validation should pass (CRC computed correctly over injected content)
        assert "INVALID_CRC" not in result.reason_codes
        assert "MISSING_FIELD" not in " ".join(result.reason_codes)


# ---------------------------------------------------------------------------
# Transaction validator
# ---------------------------------------------------------------------------

class TestTransactionValidator:
    def _decode_fields(self, payload: str) -> dict:
        return decode_payload(payload)["fields"]

    def test_matching_transaction_accepted(self):
        payload = build_payload()
        fields = self._decode_fields(payload)
        result = validate_transaction(fields, TRUSTED)
        assert result.matched
        assert result.decision == "ACCEPT"

    def test_account_mismatch_detected(self):
        payload = build_payload(account_no="9999999999")
        fields = self._decode_fields(payload)
        result = validate_transaction(fields, TRUSTED)
        assert not result.matched
        assert any(m["code"] == "ACCOUNT_MISMATCH" for m in result.mismatches)

    def test_amount_mismatch_detected(self):
        payload = build_payload(amount="9999999")
        fields = self._decode_fields(payload)
        result = validate_transaction(fields, TRUSTED)
        assert not result.matched
        assert any(m["code"] == "AMOUNT_MISMATCH" for m in result.mismatches)

    def test_merchant_name_mismatch_detected(self):
        payload = build_payload(merchant_name="EVIL MERCHANT")
        fields = self._decode_fields(payload)
        result = validate_transaction(fields, TRUSTED)
        assert not result.matched
        assert any(m["code"] == "MERCHANT_NAME_MISMATCH" for m in result.mismatches)

    def test_trusted_amount_none_skips_amount_check(self):
        """When trusted.amount is None, amount mismatch must not be raised."""
        trusted_no_amount = TrustedTransaction(
            account_number=ACCOUNT_NUMBER,
            bank_id=BANK_IDENTIFIER,
            merchant_name=MERCHANT_NAME,
            amount=None,
            currency=CURRENCY_VND,
            transaction_reference=TX_REFERENCE,
        )
        payload = build_payload(amount="9999999")
        fields = self._decode_fields(payload)
        result = validate_transaction(fields, trusted_no_amount)
        assert all(m["code"] != "AMOUNT_MISMATCH" for m in result.mismatches)
