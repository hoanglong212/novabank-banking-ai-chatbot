"""TLV parser for EMVCo QR strings.

Parses raw QR text into a structured dict, handling nested TLV blocks for:
  - Merchant Account Information (IDs 02-51)
  - Additional Data Field Template (ID 62)

This module is read-only: it never initiates transactions.
"""
from __future__ import annotations

from typing import Any


# Field IDs that contain nested TLV sub-structures
_NESTED_IDS = {str(i).zfill(2) for i in range(2, 52)} | {"62"}


def parse_tlv(raw: str) -> list[dict[str, Any]]:
    """Parse a flat TLV string into a list of records.

    Each record is a dict::

        {
            "id":    "00",
            "length": 2,
            "value": "01",
            "sub":   None | list[dict]  # only for nested IDs
        }

    Length fields may be 2 or 3 decimal digits (zero-padded).
    The parser reads 2 digits; if the resulting length would exceed the
    remaining string, it falls back to reading 3 digits.

    Raises
    ------
    ValueError
        If the string is malformed (truncated, non-numeric length, etc.).
    """
    records: list[dict[str, Any]] = []
    pos = 0
    while pos < len(raw):
        if pos + 4 > len(raw):
            raise ValueError(f"Truncated TLV at offset {pos}: not enough bytes for ID+Length")
        field_id = raw[pos:pos + 2]

        # Try 2-digit length first; if value would run over try 3-digit
        length_str2 = raw[pos + 2:pos + 4]
        if not length_str2.isdigit():
            raise ValueError(f"Non-numeric length '{length_str2}' at offset {pos}")
        length2 = int(length_str2)

        # Heuristic: if 2-digit length would fit, use it; otherwise check 3-digit
        if pos + 4 + length2 <= len(raw):
            len_width = 2
            length = length2
        elif pos + 5 <= len(raw) and raw[pos + 2:pos + 5].isdigit():
            length_str3 = raw[pos + 2:pos + 5]
            length = int(length_str3)
            len_width = 3
        else:
            len_width = 2
            length = length2

        value_start = pos + 2 + len_width
        value_end = value_start + length
        if value_end > len(raw):
            raise ValueError(
                f"Truncated value for ID {field_id}: expected {length} chars "
                f"but only {len(raw) - value_start} remain"
            )
        value = raw[value_start:value_end]

        sub = None
        if field_id in _NESTED_IDS:
            try:
                sub = parse_tlv(value)
            except ValueError:
                sub = None  # keep raw value; validation layer will flag it

        records.append({
            "id": field_id,
            "length": length,
            "value": value,
            "sub": sub,
        })
        pos = value_end
    return records


def tlv_to_dict(raw: str) -> dict[str, Any]:
    """Parse a QR payload and return a flat dict keyed by field ID.

    Nested values are stored as a nested dict under the same key.

    Example::

        {
            "00": "01",
            "38": {"00": "970436", "01": "0123456789"},
            "59": "NOVABANK TEST",
            ...
        }

    Raises ValueError if parsing fails.
    """
    records = parse_tlv(raw)
    result: dict[str, Any] = {}
    for rec in records:
        fid = rec["id"]
        if rec["sub"] is not None:
            result[fid] = tlv_to_dict(rec["value"])
        else:
            result[fid] = rec["value"]
    return result


def find_duplicate_ids(raw: str) -> list[str]:
    """Return a list of field IDs that appear more than once at the root level."""
    records = parse_tlv(raw)
    seen: dict[str, int] = {}
    for rec in records:
        seen[rec["id"]] = seen.get(rec["id"], 0) + 1
    return [fid for fid, count in seen.items() if count > 1]
