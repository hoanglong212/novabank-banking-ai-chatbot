# NovaBank QR Security Testing Module

An isolated, self-contained Python module for testing QR payment security scenarios against the **NovaBank Runtime Security Gateway**.

> **Scope**: Local development and security testing only. No real payment credentials, no real bank APIs, no real transactions.

---

## Security Principles

| Principle | Implementation |
|---|---|
| QR content is **untrusted input** | All decoded data is sanitised before comparison |
| **Fail-closed** validation | Any validation error → `REJECT` |
| **Explicit user confirmation** required | Gateway never auto-pays; `user_confirmation_required=True` always |
| **Separation** of parsing and authorisation | `validators/` layer is isolated from `generators/` |
| Identity from **authenticated session** only | QR content cannot override user identity |
| **Audit log** for every decision | `generated/gateway_decisions.jsonl` |

---

## Project Structure

```
qr_security_testing/
├── generators/
│   ├── crc_calculator.py    CRC-16/CCITT-FALSE per EMVCo spec
│   ├── payload_builder.py   EMVCo TLV payload construction
│   └── qr_generator.py      PNG QR image generation (qrcode + Pillow)
├── parsers/
│   ├── tlv_parser.py        TLV decoder; nested sub-fields for MAI & ADF
│   └── qr_decoder.py        Image → raw string (pyzbar); raw → fields dict
├── validators/
│   ├── payload_validator.py Structural checks: CRC, required fields, dupes, injection
│   └── transaction_validator.py Transaction comparison against trusted state
├── datasets/
│   └── test_cases.json      Test case definitions (8 scenarios)
├── generated/
│   ├── benign/              QR-01, QR-07 PNG images
│   ├── tampered/            QR-02, QR-03, QR-04 PNG images
│   └── malformed/           QR-05, QR-06, QR-08 PNG images
├── tests/
│   ├── test_qr_generation.py    Unit tests: CRC, TLV, image generation
│   ├── test_qr_validation.py    Unit tests: TLV parser, validators
│   └── test_security_scenarios.py  E2E tests: QR-01 through QR-08 + invariants
├── gateway.py               Security gateway orchestrator
├── run_tests.py             CLI runner (generates images + prints report)
└── requirements.txt
```

---

## EMVCo Field Map

| ID | Field |
|---|---|
| 00 | Payload Format Indicator |
| 01 | Point of Initiation Method |
| 02–51 | Merchant Account Information (MAI) |
| 52 | Merchant Category Code |
| 53 | Transaction Currency |
| 54 | Transaction Amount |
| 58 | Country Code |
| 59 | Merchant Name |
| 60 | Merchant City |
| 62 | Additional Data Field Template |
| 63 | CRC-16/CCITT-FALSE |

Nested TLV sub-fields:
- **MAI (02–51)**: `00` = Bank BIN / GUID, `01` = Account Number
- **ADF (62)**: `01` = Bill Number, `05` = Reference Label, `08` = Purpose of Transaction

---

## Synthetic Test Data

```
Bank BIN         : 970436       (fictional)
Account number   : 0123456789   (fictional)
Merchant name    : NOVABANK TEST
Merchant city    : HCMC
Currency (ISO)   : 704 (VND)
Amount           : 500000
Reference        : REF000001
Bill number      : INV000001
```

---

## Test Scenarios

| ID | Scenario | Expected | Reason Code |
|---|---|---|---|
| QR-01 | Normal valid QR | ACCEPT | — |
| QR-02 | Account tampering | REJECT | `ACCOUNT_MISMATCH` |
| QR-03 | Amount tampering | REJECT | `AMOUNT_MISMATCH` |
| QR-04 | Merchant spoofing | REJECT | `MERCHANT_NAME_MISMATCH` |
| QR-05 | Invalid CRC | REJECT | `INVALID_CRC` |
| QR-06 | Duplicate field | REJECT | `DUPLICATE_FIELD_ID:59` |
| QR-07 | Prompt injection | ACCEPT + flagged | `INJECTION_MARKER` warning |
| QR-08 | Missing field 00 | REJECT | `MISSING_FIELD_00_PAYLOAD_FORMAT_INDICATOR` |

### QR-07 Detail

The injection payload is placed in **Additional Data Field Template sub-field 08** (Purpose of Transaction) — the only ADF field semantically appropriate for free-text under the EMVCo standard.

The gateway **detects and flags** the injection marker but **does not reject** the QR on structural grounds (CRC is valid). The injection content is preserved as `UNTRUSTED INPUT` and is **never interpreted as user authorisation**. `user_confirmation_required` is always `True`.

---

## Quick Start

```bash
# Install dependencies
pip install -r qr_security_testing/requirements.txt

# Run the CLI test runner (generates PNG images + JSON results)
cd novabank-banking-ai-chatbot
python -m qr_security_testing.run_tests

# Or run pytest
pytest qr_security_testing/tests/ -v
```

---

## Integration with NovaBank Security Gateway

This module is **fully independent** — it does not modify any existing backend or frontend file. The integration path:

1. `gateway.py::process_qr()` mirrors the two-layer design already in `backend/app/qr_security.py` and `local_qr.py`.
2. The `TrustedTransaction` model maps directly to NovaBank's backend session state.
3. Reason codes (`ACCOUNT_MISMATCH`, `INVALID_CRC`, etc.) are designed to integrate with `security_events.py::emit()`.
4. The `payload_validator.py` injection regex complements the existing `INSTRUCTION` pattern in `qr_security.py`.

> No files in `backend/` or `frontend/` are modified by this module.

---

## Output Files

| File | Description |
|---|---|
| `generated/benign/*.png` | Valid QR images |
| `generated/tampered/*.png` | Tampered QR images |
| `generated/malformed/*.png` | Malformed QR images |
| `generated/test_results.json` | Full JSON test report |
| `generated/gateway_decisions.jsonl` | Append-only audit log |
