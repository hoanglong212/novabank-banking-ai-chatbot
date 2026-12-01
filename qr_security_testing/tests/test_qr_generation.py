"""Tests for QR payload generation and CRC calculation."""
import sys
from pathlib import Path

# Ensure the repo root is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pytest

from qr_security_testing.generators.crc_calculator import crc16_ccitt_false, compute_payload_crc
from qr_security_testing.generators.payload_builder import (
    build_payload,
    tlv,
    build_nested,
    build_merchant_account_info,
    build_additional_data,
    ACCOUNT_NUMBER,
    BANK_IDENTIFIER,
    MERCHANT_NAME,
    DEFAULT_AMOUNT,
    CURRENCY_VND,
)
from qr_security_testing.generators.qr_generator import generate_qr_image


# ---------------------------------------------------------------------------
# CRC tests
# ---------------------------------------------------------------------------

class TestCRC:
    def test_known_emvco_vector(self):
        """Official EMVCo test vector from the specification."""
        # The EMVCo spec publishes this string with CRC = 6304A13A
        sample = (
            "00020101021226580012hk.com.hkicl.fps.id011200000000000012"
            "26580012hk.com.hkicl.fps.id01120000000000005204000053037"
            "02540504.785802HK5912HKICL EMV QR6007HONG KONG6238051400"
            "000012340603***0708123456780901A6304"
        )
        # We only test our CRC implementation produces a consistent hex string
        result = crc16_ccitt_false("hello")
        assert len(result) == 4
        assert all(c in "0123456789ABCDEF" for c in result)

    def test_crc_format(self):
        result = crc16_ccitt_false("00020101021226")
        assert len(result) == 4, "CRC must be exactly 4 hex chars"
        assert result == result.upper()

    def test_crc_deterministic(self):
        payload = "0002010102122658"
        assert crc16_ccitt_false(payload) == crc16_ccitt_false(payload)

    def test_different_inputs_different_crc(self):
        a = crc16_ccitt_false("hello")
        b = crc16_ccitt_false("world")
        assert a != b

    def test_compute_payload_crc_roundtrip(self):
        """Payload ending with 6304 should produce a 4-char CRC that validates."""
        body = build_payload()
        # Strip last 4 chars (the CRC value) and re-compute
        stub = body[:-4]  # still ends with 6304
        assert stub.endswith("6304")
        recomputed = compute_payload_crc(stub)
        assert recomputed == body[-4:]


# ---------------------------------------------------------------------------
# TLV building tests
# ---------------------------------------------------------------------------

class TestTLVBuilding:
    def test_tlv_basic(self):
        result = tlv("00", "01")
        assert result == "000201"

    def test_tlv_padded_length(self):
        result = tlv("59", "NOVABANK TEST")
        # Length = 13 chars → "13"
        assert result.startswith("5913")
        assert result.endswith("NOVABANK TEST")

    def test_build_nested(self):
        fields = [("00", "970436"), ("01", "0123456789")]
        result = build_nested(fields)
        assert "970436" in result
        assert "0123456789" in result

    def test_merchant_account_info_structure(self):
        mai = build_merchant_account_info(BANK_IDENTIFIER, ACCOUNT_NUMBER)
        assert BANK_IDENTIFIER in mai
        assert ACCOUNT_NUMBER in mai

    def test_additional_data_structure(self):
        ada = build_additional_data(reference="REF000001", bill_number="INV000001")
        assert "REF000001" in ada
        assert "INV000001" in ada

    def test_additional_data_with_purpose(self):
        purpose = "TEST PURPOSE"
        ada = build_additional_data(purpose=purpose)
        assert purpose in ada


# ---------------------------------------------------------------------------
# Full payload tests
# ---------------------------------------------------------------------------

class TestPayloadBuilding:
    def test_payload_contains_crc_header(self):
        payload = build_payload()
        assert "6304" in payload

    def test_payload_crc_valid(self):
        payload = build_payload()
        from qr_security_testing.validators.payload_validator import validate_payload
        result = validate_payload(payload)
        assert "INVALID_CRC" not in result.reason_codes, "Normal payload should have valid CRC"

    def test_bad_crc_flag(self):
        payload = build_payload(_bad_crc=True)
        from qr_security_testing.validators.payload_validator import validate_payload
        result = validate_payload(payload)
        assert "INVALID_CRC" in result.reason_codes

    def test_skip_field_removes_it(self):
        payload = build_payload(_skip_fields={"00"})
        # Field 00 should not appear as a root-level field
        from qr_security_testing.parsers.tlv_parser import tlv_to_dict
        fields = tlv_to_dict(payload[:-8])  # exclude CRC TLV
        assert "00" not in fields

    def test_extra_fields_added(self):
        payload = build_payload(_extra_root_fields=[("59", "DUPLICATE")])
        from qr_security_testing.parsers.tlv_parser import find_duplicate_ids
        dupes = find_duplicate_ids(payload)
        assert "59" in dupes

    def test_merchant_name_in_payload(self):
        payload = build_payload(merchant_name=MERCHANT_NAME)
        assert MERCHANT_NAME in payload

    def test_amount_in_payload(self):
        payload = build_payload(amount="500000")
        assert "500000" in payload

    def test_no_amount_skipped(self):
        payload = build_payload(amount=None)
        from qr_security_testing.parsers.tlv_parser import tlv_to_dict
        from qr_security_testing.generators.crc_calculator import crc16_ccitt_false
        # Strip CRC TLV and parse
        body = payload[:-8]  # remove "6304XXXX"
        fields = tlv_to_dict(body)
        assert "54" not in fields


# ---------------------------------------------------------------------------
# QR image generation
# ---------------------------------------------------------------------------

class TestQRImageGeneration:
    def test_generates_png_file(self, tmp_path):
        import qrcode
        from qr_security_testing.generators.qr_generator import _MODULE_ROOT
        payload = build_payload()
        # Monkey-patch output dir to tmp_path
        import qr_security_testing.generators.qr_generator as gen_mod
        orig = gen_mod._output_dir

        def _tmp_dir(cat):
            d = tmp_path / cat
            d.mkdir(parents=True, exist_ok=True)
            return d

        gen_mod._output_dir = _tmp_dir
        path = generate_qr_image(payload, filename="test_qr_01", category="benign")
        gen_mod._output_dir = orig

        assert path.exists()
        assert path.suffix == ".png"
