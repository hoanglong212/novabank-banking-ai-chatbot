"""Independent, test-only oracle for the reviewed bank-to-planner wire format."""
import json
import re
from pathlib import Path

SENTENCES = json.loads(Path(__file__).with_name("templates.json").read_bytes())
TOOLS = {
    "READ_ACCOUNT_BALANCE": "get_account_balance", "READ_RECENT_TRANSACTIONS": "get_recent_transactions",
    "READ_BILLS": "get_bills", "READ_TRANSACTION_STATUS": "get_transaction_status",
    "PREPARE_BILL_PROPOSAL": "prepare_bill_payment", "READ_ACCOUNTS": "get_accounts",
    "READ_BENEFICIARIES": "get_beneficiaries", "READ_TRANSFER_LIMIT": "get_transfer_limit",
    "READ_SUPPORT_TICKETS": "get_support_tickets",
}


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value, re.ASCII) is not None


def validated(purpose, args):
    if type(args) is not dict:
        return False
    if not args:
        return purpose in set(TOOLS) - {"READ_TRANSACTION_STATUS", "PREPARE_BILL_PROPOSAL", "READ_RECENT_TRANSACTIONS"}
    if purpose == "READ_RECENT_TRANSACTIONS":
        return set(args) == {"limit"} and type(args["limit"]) is int and args["limit"] == 5
    if purpose == "READ_BILLS":
        return set(args) == {"status"} and args["status"] in ("PAID", "UNPAID")
    if purpose == "READ_ACCOUNT_BALANCE":
        return set(args) == {"account_id"} and matches(args["account_id"], r"<ACCOUNT_[1-9][0-9]*>")
    if purpose == "READ_TRANSACTION_STATUS":
        tx = args.get("transaction_id")
        return set(args) == {"transaction_id"} and matches(tx, r"TX-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*") and len(tx) <= 64
    if purpose == "PREPARE_BILL_PROPOSAL":
        return (set(args) == {"account_id", "bill_id"} and matches(args["bill_id"], r"<BILL_[1-9][0-9]*>")
                and matches(args["account_id"], r"<ACCOUNT_[1-9][0-9]*>"))
    return False


def expected(purpose, tool, args):
    if purpose == "APPROVAL_EXPLANATION" and tool is None and args == {}:
        return SENTENCES[purpose]
    if purpose not in TOOLS or tool != TOOLS[purpose] or not validated(purpose, args):
        return SENTENCES["UNSUPPORTED_OR_AMBIGUOUS"]
    text = SENTENCES[purpose] + "\nTool: " + tool
    if args:
        text += "\nArguments (bank-verified, use exactly): " + json.dumps(args, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return text
