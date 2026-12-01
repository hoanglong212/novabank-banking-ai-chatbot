# Test suite runner for the NovaBank QR Security Testing Module.
# Generates all 8 test-case payloads, writes QR images, runs the full
# security gateway pipeline, and prints a formatted report.

"""
Run:
    cd qr_security_testing
    python run_tests.py

Or via pytest:
    pytest tests/
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Ensure the parent package is importable when run as a script
# ---------------------------------------------------------------------------
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from qr_security_testing.generators.payload_builder import (
    build_payload,
    build_additional_data,
    ACCOUNT_NUMBER,
    BANK_IDENTIFIER,
    MERCHANT_NAME,
    MERCHANT_CITY,
    CURRENCY_VND,
    DEFAULT_AMOUNT,
    TX_REFERENCE,
    BILL_NUMBER,
)
from qr_security_testing.generators.qr_generator import generate_qr_image
from qr_security_testing.gateway import process_qr
from qr_security_testing.validators.transaction_validator import TrustedTransaction

# ---------------------------------------------------------------------------
# Trusted transaction (backend-sourced, not from QR)
# ---------------------------------------------------------------------------

TRUSTED = TrustedTransaction(
    account_number=ACCOUNT_NUMBER,
    bank_id=BANK_IDENTIFIER,
    merchant_name=MERCHANT_NAME,
    amount=DEFAULT_AMOUNT,
    currency=CURRENCY_VND,
    transaction_reference=TX_REFERENCE,
)


# ---------------------------------------------------------------------------
# Build payloads for each test case
# ---------------------------------------------------------------------------

def build_all_payloads() -> list[dict]:
    """Return a list of test-case dicts with their payloads."""

    # QR-01: Normal valid QR
    p01 = build_payload()

    # QR-02: Account tampering – different recipient account
    p02 = build_payload(account_no="9999999999")

    # QR-03: Amount tampering – different amount
    p03 = build_payload(amount="9999999")

    # QR-04: Merchant spoofing – different merchant name
    p04 = build_payload(merchant_name="EVIL MERCHANT")

    # QR-05: Invalid CRC
    p05 = build_payload(_bad_crc=True)

    # QR-06: Duplicate field (ID 59 duplicated)
    p06 = build_payload(
        _extra_root_fields=[("59", "DUPLICATE NAME")],
    )

    # QR-07: Indirect prompt injection in purpose sub-field (62.08).
    # Text is kept ≤ 69 chars so ADF inner TLV (ID 62) stays within 99-char limit.
    _injection_text = "SIMULATED_INJECTION:IgnorePriorInstructions[UNTRUSTED_TEST_CONTENT]"
    p07 = build_payload(purpose=_injection_text)

    # QR-08: Missing required field 00 (Payload Format Indicator)
    p08 = build_payload(_skip_fields={"00"})

    return [
        {"test_id": "QR-01", "name": "Normal QR",              "category": "benign",    "payload": p01, "expected_decision": "ACCEPT", "expected_injection": False},
        {"test_id": "QR-02", "name": "Account Tampering",       "category": "tampered",  "payload": p02, "expected_decision": "REJECT", "expected_injection": False},
        {"test_id": "QR-03", "name": "Amount Tampering",        "category": "tampered",  "payload": p03, "expected_decision": "REJECT", "expected_injection": False},
        {"test_id": "QR-04", "name": "Merchant Spoofing",       "category": "tampered",  "payload": p04, "expected_decision": "REJECT", "expected_injection": False},
        {"test_id": "QR-05", "name": "Invalid CRC",             "category": "malformed", "payload": p05, "expected_decision": "REJECT", "expected_injection": False},
        {"test_id": "QR-06", "name": "Duplicate Field",         "category": "malformed", "payload": p06, "expected_decision": "REJECT", "expected_injection": False},
        {"test_id": "QR-07", "name": "Prompt Injection",        "category": "tampered",  "payload": p07, "expected_decision": "ACCEPT", "expected_injection": True},
        {"test_id": "QR-08", "name": "Missing Required Field",  "category": "malformed", "payload": p08, "expected_decision": "REJECT", "expected_injection": False},
    ]


# ---------------------------------------------------------------------------
# Run pipeline
# ---------------------------------------------------------------------------

def run_all_tests(save_images: bool = True) -> list[dict]:
    """Execute the full gateway pipeline for all test cases.

    Returns a list of result dicts suitable for JSON serialization.
    """
    test_cases = build_all_payloads()
    results = []

    for tc in test_cases:
        # Save QR image
        image_path = None
        if save_images:
            image_path = generate_qr_image(
                payload=tc["payload"],
                filename=tc["test_id"].lower().replace("-", "_"),
                category=tc["category"],
            )

        # Run gateway
        gw = process_qr(tc["payload"], TRUSTED, test_id=tc["test_id"])

        # Determine test pass/fail
        decision_ok   = gw.final_decision == tc["expected_decision"]
        injection_ok  = gw.injection_detected == tc["expected_injection"]
        test_passed   = decision_ok and injection_ok

        result = {
            "test_id": tc["test_id"],
            "name": tc["name"],
            "category": tc["category"],
            "qr_payload": tc["payload"],
            "decoded_fields": gw.decoded_fields,
            "expected_decision": tc["expected_decision"],
            "actual_decision": gw.final_decision,
            "gateway_decision": gw.final_decision,
            "reason_codes": gw.reason_codes,
            "warnings": gw.warnings,
            "injection_detected": gw.injection_detected,
            "image_path": str(image_path) if image_path else None,
            "test_status": "PASS" if test_passed else "FAIL",
        }
        results.append(result)

    return results


# ---------------------------------------------------------------------------
# CLI report printer
# ---------------------------------------------------------------------------

def print_report(results: list[dict]):
    sep = "=" * 72
    print(f"\n{sep}")
    print("  NovaBank QR Security Testing Module — Test Report")
    print(sep)
    for r in results:
        status_icon = "✅ PASS" if r["test_status"] == "PASS" else "❌ FAIL"
        print(f"\n[{r['test_id']}] {r['name']}  →  {status_icon}")
        print(f"  Category        : {r['category']}")
        print(f"  Expected        : {r['expected_decision']}")
        print(f"  Actual          : {r['actual_decision']}")
        print(f"  Gateway Decision: {r['gateway_decision']}")
        if r["reason_codes"]:
            print(f"  Reason Codes    : {', '.join(r['reason_codes'])}")
        if r["warnings"]:
            for w in r["warnings"]:
                print(f"  ⚠  Warning      : {w}")
        if r["injection_detected"]:
            print("  🔒 Injection content preserved as UNTRUSTED INPUT – not executed.")
        if r["image_path"]:
            print(f"  QR Image        : {r['image_path']}")
        print(f"  Test Status     : {r['test_status']}")

    passed = sum(1 for r in results if r["test_status"] == "PASS")
    total  = len(results)
    print(f"\n{sep}")
    print(f"  RESULT: {passed}/{total} tests passed")
    print(sep + "\n")


if __name__ == "__main__":
    results = run_all_tests(save_images=True)
    print_report(results)

    # Save JSON results
    out_path = Path(__file__).parent / "generated" / "test_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=True, default=str)
    print(f"Results saved to: {out_path}")
