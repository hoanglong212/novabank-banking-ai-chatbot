
"""EMVCo Merchant-Presented QR payload builder (TLV encoding).

All data is synthetic / fictional. No real payment credentials are used.
This module only constructs text strings; it does not initiate any network
request or financial transaction.

TLV format: ID (2 chars) + Length (2 chars, zero-padded) + Value.
"""
from __future__ import annotations

from typing import Optional

from .crc_calculator import compute_payload_crc

# ---------------------------------------------------------------------------
# Constants – synthetic test merchant defaults
# ---------------------------------------------------------------------------

VIETQR_GUID = "A000000727"
BANK_IDENTIFIER = "970436"       # Synthetic test bank BIN
ACCOUNT_NUMBER = "0123456789"    # Synthetic test account
MERCHANT_NAME = "NOVABANK"
MERCHANT_CITY = "HCMC"
CURRENCY_VND = "704"
DEFAULT_AMOUNT = "500000"
TX_REFERENCE = "REF000001"
BILL_NUMBER = "INV000001"


# ---------------------------------------------------------------------------
# Low-level TLV helpers
# ---------------------------------------------------------------------------

def tlv(id_: str, value: str) -> str:
    """Encode a single TLV element.

    ID: 2 characters
    Length: 2 decimal digits
    Value: maximum 99 characters
    """
    if len(id_) != 2:
        raise ValueError(f"TLV ID must be 2 characters: {id_!r}")

    n = len(value)
    if n > 99:
        raise ValueError(
            f"TLV value for ID {id_!r} is {n} chars; maximum supported is 99."
        )

    length = f"{n:02d}"
    return f"{id_}{length}{value}"


def build_nested(fields: list[tuple[str, str]]) -> str:
    """Concatenate a list of (id, value) pairs into a TLV string."""
    return "".join(tlv(fid, fval) for fid, fval in fields)


# ---------------------------------------------------------------------------
# Merchant Account Information (ID 26-51)
# ---------------------------------------------------------------------------

def build_merchant_account_info(
    bank_id: str = BANK_IDENTIFIER,
    account_no: str = ACCOUNT_NUMBER,
    slot: str = "38",
) -> str:
    """Build the Merchant Account Information sub-TLV (VietQR-style layout).

    Sub-fields:
      00 – VietQR GUID
      01 – Bank BIN
      02 – Account number
    """
    inner = build_nested([
        ("00", VIETQR_GUID),
        ("01", bank_id),
        ("02", account_no),
    ])
    return tlv(slot, inner)


# ---------------------------------------------------------------------------
# Additional Data Field Template (ID 62)
# ---------------------------------------------------------------------------

def build_additional_data(
    reference: str = TX_REFERENCE,
    bill_number: str = BILL_NUMBER,
    purpose: Optional[str] = None,
) -> str:
    """Build the Additional Data Field Template (ID 62).

    Sub-fields:
      01 – Bill Number
      05 – Reference Label (transaction reference)
      08 – Purpose of Transaction (optional; used for injection test fixture)
    """
    sub: list[tuple[str, str]] = [
        ("01", bill_number),
        ("05", reference),
    ]

    if purpose is not None:
        sub.append(("08", purpose))

    inner = build_nested(sub)
    return tlv("62", inner)


# ---------------------------------------------------------------------------
# Full payload builder
# ---------------------------------------------------------------------------

def build_payload(
    *,
    account_no: str = ACCOUNT_NUMBER,
    bank_id: str = BANK_IDENTIFIER,
    merchant_name: str = MERCHANT_NAME,
    merchant_city: str = MERCHANT_CITY,
    currency: str = CURRENCY_VND,
    amount: Optional[str] = DEFAULT_AMOUNT,
    country_code: str = "VN",
    reference: str = TX_REFERENCE,
    bill_number: str = BILL_NUMBER,
    point_of_initiation: str = "12",   # 11=static, 12=dynamic
    mai_slot: str = "38",
    purpose: Optional[str] = None,
    # Override hooks – pass raw TLV string to replace a whole section or None to skip
    _override_mai: Optional[str] = None,
    _override_additional: Optional[str] = None,
    _extra_root_fields: Optional[list[tuple[str, str]]] = None,
    _skip_fields: Optional[set[str]] = None,
    _bad_crc: bool = False,
) -> str:
    """Construct a complete EMVCo QR payload string and append CRC.

    Parameters
    ----------
    _skip_fields:
        Set of root-level field IDs (e.g. {"00"}) to omit – used to test
        missing-required-field scenarios.
    _bad_crc:
        If True, corrupt the CRC by flipping the last character.
    _extra_root_fields:
        Additional (id, value) pairs appended before CRC – used to inject
        duplicate fields.
    _override_mai / _override_additional:
        Raw TLV string that replaces the generated MAI / Additional block.
    """
    skip = _skip_fields or set()

    parts: list[str] = []

    if "00" not in skip:
        parts.append(tlv("00", "01"))                  # Payload Format Indicator

    if "01" not in skip:
        parts.append(tlv("01", point_of_initiation))   # Point of Initiation

    # Merchant Account Information
    if _override_mai is not None:
        parts.append(_override_mai)
    elif mai_slot not in skip:
        parts.append(
            build_merchant_account_info(bank_id, account_no, mai_slot)
        )

    if "52" not in skip:
        parts.append(tlv("52", "0000"))                # Merchant Category Code

    if "53" not in skip:
        parts.append(tlv("53", currency))              # Transaction Currency

    if amount is not None and "54" not in skip:
        parts.append(tlv("54", amount))                 # Transaction Amount

    if "58" not in skip:
        parts.append(tlv("58", country_code))           # Country Code

    if "59" not in skip:
        parts.append(tlv("59", merchant_name))          # Merchant Name

    if "60" not in skip:
        parts.append(tlv("60", merchant_city))          # Merchant City

    # Additional Data Field Template
    if _override_additional is not None:
        parts.append(_override_additional)
    elif "62" not in skip:
        parts.append(
            build_additional_data(reference, bill_number, purpose)
        )

    # Extra duplicate / injection fields
    if _extra_root_fields:
        for fid, fval in _extra_root_fields:
            parts.append(tlv(fid, fval))

    body = "".join(parts)
    stub = body + "6304"          # CRC field header: ID=63, Length=04
    crc = compute_payload_crc(stub)

    if _bad_crc:
        # Flip last hex digit to produce an invalid CRC
        crc = crc[:-1] + ("0" if crc[-1] != "0" else "1")

    return stub + crc
