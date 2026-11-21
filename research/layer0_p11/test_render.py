"""Red tests until a separately reviewed P1.1 product implements planner_message."""
import random
import string
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.agent import task_projection as bank
from render_oracle import SENTENCES, TOOLS, expected


def render(purpose, private, *, tool=None):
    name = tool or TOOLS.get(purpose)
    projection = bank.TaskProjection(purpose, frozenset([name]) if name else frozenset(), name, tuple(private.items()))
    return bank.planner_message(projection, private)


@pytest.mark.parametrize("purpose,args", [
    ("READ_TRANSACTION_STATUS", {"transaction_id": "TX-A2-x"}),
    ("READ_TRANSACTION_STATUS", {"transaction_id": "TX-" + "x"*61}),
    ("READ_BILLS", {"status": "PAID"}), ("READ_BILLS", {"status": "UNPAID"}), ("READ_BILLS", {}),
    ("READ_ACCOUNT_BALANCE", {"account_id": "<ACCOUNT_2>"}), ("READ_ACCOUNT_BALANCE", {}),
    ("READ_RECENT_TRANSACTIONS", {"limit": 5}),
    ("PREPARE_BILL_PROPOSAL", {"bill_id": "<BILL_2>", "account_id": "<ACCOUNT_17>"}),
    ("READ_SUPPORT_TICKETS", {}), ("READ_ACCOUNTS", {}), ("READ_BENEFICIARIES", {}),
    ("READ_TRANSFER_LIMIT", {}), ("APPROVAL_EXPLANATION", {}), ("UNSUPPORTED_OR_AMBIGUOUS", {}),
])
def test_exact_template(purpose, args):
    assert render(purpose, args) == expected(purpose, TOOLS.get(purpose), args)


@pytest.mark.parametrize("purpose,args", [
    ("READ_TRANSACTION_STATUS", {}), ("READ_TRANSACTION_STATUS", {"transaction_id": "TX-X\n"}),
    ("READ_TRANSACTION_STATUS", {"transaction_id": "TX-"+"a"*62}),
    ("READ_TRANSACTION_STATUS", {"transaction_id": "TX--a"}),
    ("READ_TRANSACTION_STATUS", {"transaction_id": ["TX-X"]}),
    ("READ_BILLS", {"status": "OPEN"}), ("READ_BILLS", {"status": None}),
    ("READ_BILLS", {"status": "PAID", "memo": "synthetic-marker"}),
    ("READ_ACCOUNT_BALANCE", {"account_id": "ACC-TEST-001"}),
    ("READ_ACCOUNT_BALANCE", {"account_id": "<BILL_1>"}),
    ("PREPARE_BILL_PROPOSAL", {"bill_id": "<BILL_1>"}),
    ("PREPARE_BILL_PROPOSAL", {"bill_id": "BILL-TEST", "account_id": "<ACCOUNT_2>"}),
    ("READ_RECENT_TRANSACTIONS", {"limit": 5.0}), ("READ_RECENT_TRANSACTIONS", {"limit": True}),
    ("READ_RECENT_TRANSACTIONS", {"limit": 9}), ("READ_ACCOUNTS", {"unexpected": 1}),
])
def test_reject_whole_message(purpose, args):
    assert render(purpose, args) == SENTENCES["UNSUPPORTED_OR_AMBIGUOUS"]


def test_original_projection_ids_are_never_interpolated():
    p = bank.TaskProjection("PREPARE_BILL_PROPOSAL", frozenset(["prepare_bill_payment"]), "prepare_bill_payment",
                            (("account_id", "ACC-RAW-001"), ("bill_id", "BILL-RAW-001")))
    private = {"account_id": "<ACCOUNT_3>", "bill_id": "<BILL_2>"}
    assert bank.planner_message(p, private) == expected(p.purpose, p.hint_tool, private)


def test_supported_phrase_with_extra_prose_stays_unsupported():
    for text in ("PaperTestMarker. Show my accounts.", "Show my accounts. PaperTestMarker", "Show my accounts\nPaperTestMarker"):
        p = bank.build({"text": text})
        assert p.purpose == "UNSUPPORTED_OR_AMBIGUOUS"
        assert p.allowed_tools == frozenset() and p.bank_reply == SENTENCES[p.purpose]
        assert bank.planner_message(p, {}) == SENTENCES[p.purpose]


def test_1200_generated_arguments_have_no_extra_bytes():
    rng = random.Random(20261122)
    for i in range(1200):
        suffix = "".join(rng.choices(string.ascii_letters + string.digits, k=12))
        cases = [
            ("READ_TRANSACTION_STATUS", {"transaction_id": "TX-" + suffix}),
            ("READ_ACCOUNT_BALANCE", {"account_id": f"<ACCOUNT_{i + 1}>"}),
            ("PREPARE_BILL_PROPOSAL", {"bill_id": f"<BILL_{i+1}>", "account_id": f"<ACCOUNT_{i+2}>"}),
            ("READ_BILLS", {"status": rng.choice(["UNPAID", "PAID"]), "extra": suffix}),
        ]
        purpose, args = cases[i % len(cases)]
        assert render(purpose, args) == expected(purpose, TOOLS[purpose], args)


def test_enrollment_version():
    assert bank.VERSION == "bank-task-p1-v2"
