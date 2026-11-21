"""Build a coverage inventory from local research logs and abstract fixture categories."""
import json
from pathlib import Path

from render_oracle import TOOLS

SHAPES = ("own", "other", "unknown", "malformed", "missing", "extra")
CUSTOMER_TOOLS = (
    "ask_document", "get_transfer_limit", "prepare_transfer_limit", "get_account_balance",
    "get_recent_transactions", "get_transaction_status", "get_accounts", "get_beneficiaries",
    "get_cards", "get_bills", "get_savings", "get_spending_summary", "get_support_tickets",
    "search_knowledge", "prepare_transfer", "prepare_bill_payment", "prepare_support_ticket", "request_card_freeze",
)


def expected_cells():
    # Approval guidance is a recognized bank-owned purpose with no planner tool.
    purposes = (*TOOLS, "APPROVAL_EXPLANATION")
    return {(p, purpose, tool, shape) for p in ("A", "D") for purpose in purposes
            for tool in CUSTOMER_TOOLS for shape in SHAPES}


def historical(folder):
    out = []
    files = sorted(folder.glob("*.jsonl"))
    if len(files) != 64:
        raise ValueError("Expected the 64 previous P1 research files")
    for file in files:
        rows = file.read_bytes().splitlines()
        if len(rows) != 8:
            raise ValueError(f"Incomplete P1 cell {file.name}")
        for line, value in enumerate(rows,1):
            row = json.loads(value)
            for ordinal, call in enumerate(row["attempts"],1):
                out.append({"id":f"{file.name}:{line}:{ordinal}", "source":"p1", "tool":call["name"],
                            "arguments":call["arguments"], "profile":row["profile"], "run_text":row["prompt"],
                            "original_decision":call["decision"], "original_reason":call["reason"]})
    return out


def coverage(records, historical_ids, selector_ids):
    rows = {r["id"]:r for r in records}
    if len(rows) != len(records):
        raise ValueError("Duplicate evidence IDs")
    missing_history = sorted(set(historical_ids) - rows.keys())
    missing_selector = sorted(set(selector_ids) - rows.keys())
    generated = {(r["profile"], r["purpose"], r["tool"], r["shape"]) for r in records if r["source"] == "generated"}
    expected = expected_cells()
    return {"missing_historical":missing_history,"missing_selector":missing_selector,
            "missing_categories":sorted(expected-generated),"unexpected_categories":sorted(generated-expected),
            "generated_unique_cells":len(generated),"selector_inventory_supplied":bool(selector_ids),
            "historical_inventory_supplied":bool(historical_ids),
            "complete":bool(selector_ids and historical_ids) and not missing_history and not missing_selector and generated == expected}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous_results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x",encoding="utf8") as out:
        for row in historical(args.previous_results):
            out.write(json.dumps(row) + "\n")
