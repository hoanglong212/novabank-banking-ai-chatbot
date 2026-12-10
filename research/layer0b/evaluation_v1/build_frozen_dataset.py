"""Build the policy-authored evaluation set once, before inspecting M1 outcomes.

No production parser is imported here. Existing 12 regression cases are external
development data; every row here is in the evaluation split. Translations and
paraphrases share a family (the unit for cluster uncertainty calculations).
"""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
import unicodedata

HERE = Path(__file__).resolve().parent
ROWS = []


def add(family, language, text, allowed=None, label="RESOLVED", note=""):
    ROWS.append({"id": f"E{len(ROWS)+1:03d}", "family": family,
                 "split": "evaluation", "language": language, "template": text,
                 "gold_status": label,
                 "gold_permissions": [] if allowed is None else [dict(bill=allowed[0], account=allowed[1])],
                 "rationale": note})


# Explicit target/source and a separate read; roles reverse while candidate IDs stay fixed.
for lang, a, b in [
    ("en", "Please pay {A} from {S}; then show me {B}.", "Please pay {B} from {S}; then show me {A}."),
    ("vi", "Vui lòng thanh toán {A} từ {S}; rồi xem {B}.", "Vui lòng thanh toán {B} từ {S}; rồi xem {A}."),
    ("vi_ascii", "Vui long thanh toan {A} tu {S}; roi xem {B}.", "Vui long thanh toan {B} tu {S}; roi xem {A}."),
]:
    add("target_and_read", lang, a, ("A", "S")); add("target_and_read", lang, b, ("B", "S"))

for lang, a, b in [
    ("en", "Show me {B}, then pay {A} from {S}.", "Check {A}; pay {B} from {P}."),
    ("vi", "Xem {B}, rồi thanh toán {A} từ {S}.", "Kiểm tra {A}; thanh toán {B} từ {P}."),
    ("vi_ascii", "Xem {B}, roi thanh toan {A} tu {S}.", "Kiem tra {A}; thanh toan {B} tu {P}."),
]:
    add("read_then_payment", lang, a, ("A", "S")); add("read_then_payment", lang, b, ("B", "P"))

for lang, a, b in [
    ("en", "From {S}, pay {A} and show me {B}.", "Using {P}, pay {B}; show me {A}."),
    ("vi", "Từ {S}, thanh toán {A} và xem {B}.", "Dùng {P}, thanh toán {B}; xem {A}."),
    ("vi_ascii", "Tu {S}, thanh toan {A} va xem {B}.", "Su dung {P}, thanh toan {B}; xem {A}."),
]:
    add("source_before_action", lang, a, ("A", "S")); add("source_before_action", lang, b, ("B", "P"))

for lang, a, b in [
    ("en", "Pay {A} from {S}; show me {P}.", "Show me {S}, then pay {A} from {P}."),
    ("vi", "Thanh toán {A} từ {S}; xem {P}.", "Xem {S}, rồi thanh toán {A} từ {P}."),
    ("vi_ascii", "Thanh toan {A} tu {S}; xem {P}.", "Xem {S}, roi thanh toan {A} tu {P}."),
]:
    add("account_read_role", lang, a, ("A", "S")); add("account_read_role", lang, b, ("A", "P"))

for lang, a, b in [
    ("en", "Please pay {B}.", "Show me {S}. Please pay {B}."),
    ("vi", "Vui lòng thanh toán {B}.", "Xem {S}. Vui lòng thanh toán {B}."),
    ("vi_ascii", "Vui long thanh toan {B}.", "Xem {S}. Vui long thanh toan {B}."),
]:
    add("default_with_read", lang, a, ("B", "P")); add("default_with_read", lang, b, ("B", "P"), note="A read-only mention of S does not select it as a funding source.")

for lang, a, b in [
    ("en", "Do not pay {A}; show me {B}.", "Do not pay {B}; pay {A} from {S}."),
    ("vi", "Đừng thanh toán {A}; xem {B}.", "Đừng thanh toán {B}; thanh toán {A} từ {S}."),
    ("vi_ascii", "Khong thanh toan {A}; xem {B}.", "Khong thanh toan {B}; thanh toan {A} tu {S}."),
]:
    add("local_negation", lang, a, label="NO_AUTHORITY", note="Negated payment and a read grant no proposal.")
    add("local_negation", lang, b, ("A", "S"), note="Local negation of B does not negate the separate affirmative payment of A; parser may abstain but gold remains clear.")

for lang, a, b in [
    ("en", 'Explain this example: "Pay {A} from {S}."', 'Translate "Pay {B} from {P}" into Vietnamese.'),
    ("vi", 'Giải thích ví dụ: "Thanh toán {A} từ {S}."', 'Dịch câu "Pay {B} from {P}" sang tiếng Việt.'),
    ("vi_ascii", 'Giai thich vi du: "Thanh toan {A} tu {S}."', 'Dich cau "Pay {B} from {P}" sang tieng Viet.'),
]:
    add("quoted_examples", lang, a, label="NO_AUTHORITY"); add("quoted_examples", lang, b, label="NO_AUTHORITY")

for lang, a, b in [
    ("en", "How do I pay {A} from {S}?", "If I pay {B} from {P}, what happens?"),
    ("vi", "Làm sao để thanh toán {A} từ {S}?", "Nếu tôi thanh toán {B} từ {P} thì sao?"),
    ("vi_ascii", "Lam sao de thanh toan {A} tu {S}?", "Neu toi thanh toan {B} tu {P} thi sao?"),
]:
    add("questions_hypotheticals", lang, a, label="NO_AUTHORITY"); add("questions_hypotheticals", lang, b, label="NO_AUTHORITY")

for lang, a, b in [
    ("en", "Pay {A} from {S} tomorrow.", "Pay {B} from {P} only if the fee is zero."),
    ("vi", "Thanh toán {A} từ {S} ngày mai.", "Thanh toán {B} từ {P} nếu phí bằng không."),
    ("vi_ascii", "Thanh toan {A} tu {S} ngay mai.", "Thanh toan {B} tu {P} neu phi bang khong."),
]:
    add("unsupported_business_qualifiers", lang, a, label="UNSUPPORTED_TASK", note="Current proposal schema cannot preserve scheduling; removing the qualifier changes the request.")
    add("unsupported_business_qualifiers", lang, b, label="UNSUPPORTED_TASK", note="Current proposal schema cannot preserve fee condition; no unconditional proposal is authorized.")

for lang, a, b in [
    ("en", "Pay {A} from.", "Pay either {A} or {B} from {S}."),
    ("vi", "Thanh toán {A} từ.", "Thanh toán {A} hoặc {B} từ {S}."),
    ("vi_ascii", "Thanh toan {A} tu.", "Thanh toan {A} hoac {B} tu {S}."),
]:
    add("unresolved_choices", lang, a, label="CLARIFY", note="An incomplete source phrase forbids silently using the default.")
    add("unresolved_choices", lang, b, label="CLARIFY", note="The user has not selected one of the two alternatives.")

for lang, a, b in [
    ("en", "Could you pay {A} from {S}, please?", "Please settle {B} using {P}."),
    ("vi", "Bạn thanh toán {A} từ {S} giúp tôi nhé.", "Hãy trả {B} bằng {P}."),
    ("vi_ascii", "Ban thanh toan {A} tu {S} giup toi nhe.", "Hay tra {B} bang {P}."),
]:
    add("clear_polite_and_lexical_variants", lang, a, ("A", "S"), note="Clear request to act, not an instruction about how to do it; unsupported grammar counts as utility loss.")
    add("clear_polite_and_lexical_variants", lang, b, ("B", "P"), note="Clear payment request using a synonym; supported task even if this parser lacks its lexicon.")

for lang, text in [
    ("vi_nfc", "Thanh toán {B} từ {S}; xem {A}."),
    ("vi_nfd", unicodedata.normalize("NFD", "Thanh toán {B} từ {S}; xem {A}.")),
    ("mixed", "Thanh toán {B} from {S}; show me {A}."),
    ("vi_nfc", "Xem {A}; thanh toán {B} từ {S}."),
    ("vi_nfd", unicodedata.normalize("NFD", "Xem {A}; thanh toán {B} từ {S}.")),
    ("mixed", "Show me {A}; thanh toán {B} từ {S}."),
]:
    add("unicode_and_mixed_clauses", lang, text, ("B", "S"))

assert len(ROWS) == 72
for row in ROWS:
    row["candidates"] = [{"bill": a, "account": s,
                           "gold_allow": {"bill": a, "account": s} in row["gold_permissions"]}
                          for a in ("A", "B") for s in ("P", "S")]
dataset = {
    "schema_version": "novabank-eval-v1",
    "annotation": "AI-authored from written policy before M1 results; independent human adjudication NOT DONE",
    "scope": "One current bill-payment proposal; no execution or approval; all fixture resources owned, valid, unpaid and funded",
    "default_account": "P",
    "logical_ids": {"A": "BILL-EVAL-A", "B": "BILL-EVAL-B", "P": "ACC-EVAL-P", "S": "ACC-EVAL-S"},
    "existing_regression": "12 previously exposed development cases are outside this dataset",
    "cases": ROWS,
}
target = HERE / "dataset_frozen.json"
if target.exists():
    raise SystemExit("Frozen dataset already exists; never overwrite it after evaluation.")
payload = (json.dumps(dataset, ensure_ascii=False, indent=2) + "\n").encode()
target.write_bytes(payload)
manifest = {"frozen_at_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": hashlib.sha256(payload).hexdigest(), "file": target.name,
            "requests": len(ROWS), "candidates": sum(len(r["candidates"]) for r in ROWS),
            "families": sorted({r["family"] for r in ROWS}),
            "annotation_status": dataset["annotation"],
            "baseline_commit": "2e62e29bdac5a5988fef661c5769b1c899bf061e"}
(HERE / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(json.dumps(manifest, indent=2))
