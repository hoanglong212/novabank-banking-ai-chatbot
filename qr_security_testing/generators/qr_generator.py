"""QR image generator.

Wraps the ``qrcode`` library to produce PNG images from EMVCo payload strings
and saves them to the appropriate ``generated/`` sub-directory.

No network calls or real payment operations are performed here.
"""
from __future__ import annotations

import os
from pathlib import Path

import qrcode
from qrcode.image.pil import PilImage

# Root directory of this module
_MODULE_ROOT = Path(__file__).resolve().parent.parent


def _output_dir(category: str) -> Path:
    """Return (and create if necessary) the generated/<category>/ directory."""
    d = _MODULE_ROOT / "generated" / category
    d.mkdir(parents=True, exist_ok=True)
    return d


def generate_qr_image(
    payload: str,
    filename: str,
    category: str = "benign",
    error_correction: int = qrcode.constants.ERROR_CORRECT_M,
) -> Path:
    """Generate a QR PNG from *payload* and write it to ``generated/<category>/<filename>.png``.

    Returns the absolute path of the saved file.
    """
    qr = qrcode.QRCode(
        version=None,  # auto-size
        error_correction=error_correction,
        box_size=6,
        border=4,
    )
    qr.add_data(payload)
    qr.make(fit=True)

    img: PilImage = qr.make_image(fill_color="black", back_color="white")
    out_path = _output_dir(category) / f"{filename}.png"
    img.save(str(out_path))
    return out_path


def generate_all_test_qr_images(test_cases: list[dict]) -> dict[str, Path]:
    """Generate QR images for every test case dict and return a mapping of
    test_id → file path.

    Each dict is expected to have keys:
        ``test_id``, ``payload``, ``category``  (benign/tampered/malformed)
    """
    results: dict[str, Path] = {}
    for tc in test_cases:
        path = generate_qr_image(
            payload=tc["payload"],
            filename=tc["test_id"].lower().replace("-", "_"),
            category=tc.get("category", "benign"),
        )
        results[tc["test_id"]] = path
    return results
