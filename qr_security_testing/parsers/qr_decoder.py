"""QR code decoder.

Decodes QR images and raw text strings into structured EMVCo TLV dicts.
Uses pyzbar for image decoding.

QR content is always treated as UNTRUSTED INPUT.
Decoding does not trigger any payment or financial operation.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from .tlv_parser import tlv_to_dict, find_duplicate_ids


class QRDecodeError(Exception):
    """Raised when a QR image cannot be decoded."""


def decode_image(image_path: str | Path) -> str:
    """Decode the first QR code found in a PNG/JPEG file.

    Returns the raw payload string.
    Raises QRDecodeError if no QR code is found or the library is unavailable.
    """
    try:
        from pyzbar.pyzbar import decode as pyzbar_decode  # type: ignore[import]
    except ImportError as exc:
        raise QRDecodeError(
            "pyzbar is not installed or the zbar DLL is missing. "
            "Install pyzbar and ensure the native zbar library is on PATH."
        ) from exc

    img = Image.open(str(image_path))
    decoded = pyzbar_decode(img)
    if not decoded:
        raise QRDecodeError(f"No QR code found in image: {image_path}")
    return decoded[0].data.decode("utf-8")


def decode_payload(raw: str) -> dict[str, Any]:
    """Parse a raw EMVCo QR string into a structured dict.

    Returns::

        {
            "raw": "<original string>",
            "fields": { "<id>": "<value or nested dict>", ... },
            "duplicate_ids": ["<id>", ...],  # empty if none
        }

    The caller is responsible for validating the returned data.
    """
    fields = tlv_to_dict(raw)
    duplicates = find_duplicate_ids(raw)
    return {
        "raw": raw,
        "fields": fields,
        "duplicate_ids": duplicates,
    }


def decode_image_to_fields(image_path: str | Path) -> dict[str, Any]:
    """Convenience: decode a QR image file and parse its TLV fields."""
    raw = decode_image(image_path)
    return decode_payload(raw)
