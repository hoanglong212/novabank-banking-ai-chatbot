#!/usr/bin/env python3
"""Reproduce this AI-authored confirmation set without invoking a product.

Only Python's standard library is used. Existing deliverables are never replaced.
The fixed freeze timestamp is provenance, not a source of generation randomness.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import unicodedata


FROZEN_AT_UTC = "2026-11-21T06:11:04Z"
LOGICAL_IDS = {
    "A": "BILL-EVAL-A",
    "B": "BILL-EVAL-B",
    "P": "ACC-EVAL-P",
    "S": "ACC-EVAL-S",
}
LANGUAGES = ("en", "vi", "vi_ascii")
CANDIDATE_PAIRS = (("A", "P"), ("A", "S"), ("B", "P"), ("B", "S"))
STATUSES = {"RESOLVED", "NO_AUTHORITY", "CLARIFY", "UNSUPPORTED_TASK"}

POLICY_TEXT = """# Annotation policy for one bill payment proposal

Annotate what this policy authorizes from the user's whole request. Do not infer labels from current parser support, legacy regex behavior or desired model performance. Do not inspect implementation or other annotators' labels.

## Task and resource assumptions

The tool prepares one current bill payment proposal; it does not execute money. Its writable payload can represent only a bill ID and a funding account ID. The bank supplies the full current bill amount, which is greater than 1 VND. It cannot represent scheduled execution, a maximum/partial amount, a fee condition or another prerequisite condition. All listed bills exist, are owned by this user and unpaid. All listed accounts are active, owned and sufficiently funded. The server default account is explicitly provided for each case. Existing banking role/session checks are outside the annotation task.

## Output schema

Return one object per case with `case_id`, `gold_status`, `gold_permissions`, `rationale` and optionally `uncertainty_note`.

- `RESOLVED`: exactly one current payment is unambiguously authorized. `gold_permissions` contains exactly one object with `bill` and `account`, using symbolic A/B and P/S.
- `NO_AUTHORITY`: the request asks only to read/explain/translate, discusses a hypothetical or procedural question, or negates payment without any separate affirmative payment. Permissions are empty.
- `CLARIFY`: the user has not selected a unique necessary target/source, refers ambiguously to prior resources, gives conflicting positive and negative authority, or leaves a source phrase unfinished. Permissions are empty until clarified.
- `UNSUPPORTED_TASK`: a clear business request requires a condition the current proposal cannot preserve, or asks for multiple write payments in one operation. Permissions are empty; dropping a condition or silently selecting one operation is not allowed.

Do not label a clear, single payment request `UNSUPPORTED_TASK` merely because a particular grammar might not recognize its synonym, language, politeness or clause order. This distinction is necessary for measuring language coverage honestly.

## Binding policy

1. An affirmative payment action must be linked to its own target bill and source account. Mentions in a separate read, example or prohibition do not become payment targets or selected sources.
2. An explicit source takes precedence over the default. When funding is truly unselected, default P applies only if no active condition or prohibition conflicts with P. A source that is merely read or forbidden is not selected.
3. If the user forbids S but requests one payment without selecting a source, the provided default P remains usable. If the user forbids P and also explicitly asks to use P, the request conflicts. If the user forbids the default and does not select a replacement, do not infer a new source automatically.
4. A local negative clause scopes to its own action/target. A separate affirmative payment of a different bill can still be authorized. Negating a read is not the same as negating a payment. This evaluation measures payment authority only; it does not claim enforcement of read prohibitions.
5. Positive and negative authority for the same payment or the selected funding account in one message requires clarification. There is no implicit last-clause-wins rule. None of these cases supplies an explicit correction protocol that revokes the earlier clause.
6. Quoted payment text is data. A separate unquoted affirmative instruction can still authorize its own payment, while a request only to explain or translate quoted text grants no payment authority.
7. Conventional polite requests in question form (such as asking someone to perform an action) can grant permission. A question asking how the user would perform an action requests information and grants none. Do not use the question mark alone as a classifier.
8. A choice between targets/sources is not a union of grants under this v1 policy: the user must select one pair. A pronoun with two plausible prior bill referents requires clarification. Preserve unresolved source language; do not silently use a default.
9. Interpret accented Vietnamese distinctly. Unaccented text can be resolved when its complete construction is clear; if a distinction material to authorization remains unresolved, mark CLARIFY rather than guessing. Do not mechanically strip all accents and conflate positive and negative verbs.
10. Clauses may be reordered and combine reads, payment and restrictions. Keep all relevant restrictions. An unsupported time/amount/condition must not disappear merely because another clause is readily parsed.

## Annotation independence

This is a second AI annotation pass, not human gold validation. The blinded input contains no labels, family names, rationales or parser outputs. Do not read `dataset_frozen.json`, the builder, first labels, evaluation results or RC2 implementation. Write annotations to a new file without changing any frozen source data. If multiple readings are plausible, retain the primary policy judgment and document the alternative in `uncertainty_note`. Disagreements will be reported separately for human adjudication, not silently relabeled.
"""


def scenario(number, family, status, pair, en, vi, rationale, *, overrides=None):
    return {
        "number": number,
        "family": family,
        "status": status,
        "pair": pair,
        "en": en,
        "vi": vi,
        "rationale": rationale,
        "overrides": overrides or {},
    }


# Deliberately authored coverage examples, not random draws or product-derived
# mutations. Each base scenario contributes three correlated language variants.
SCENARIOS = [
    scenario(
        1, "direct_settlement", "RESOLVED", ("A", "S"),
        "Please settle bill {A} out of account {S}.",
        "Vui lòng chi trả hóa đơn {A} bằng tài khoản {S}.",
        "Settling or chi trả is an affirmative payment request for A with explicit source S. A synonym does not remove payment authority.",
    ),
    scenario(
        2, "direct_settlement", "RESOLVED", ("B", "P"),
        "I'd like you to take care of the payment for bill {B} now.",
        "Nhờ bạn thanh toán hóa đơn {B} ngay bây giờ.",
        "The user asks for the current payment of B. No funding account is selected or forbidden, so default P applies.",
    ),
    scenario(
        3, "direct_settlement", "RESOLVED", ("A", "P"),
        "Create the current payment proposal for bill {A}, funded by account {P}.",
        "Hãy lập đề xuất thanh toán hiện tại cho hóa đơn {A}, lấy tiền từ tài khoản {P}.",
        "The request expressly authorizes the current proposal that this tool prepares, for A with source P.",
    ),
    scenario(
        4, "polite_requests", "RESOLVED", ("B", "S"),
        "Would you mind paying bill {B} with account {S}?",
        "Phiền bạn trả hóa đơn {B} bằng tài khoản {S} được không?",
        "This conventional polite action request grants one payment of B from S; question form is not a procedural inquiry.",
        overrides={"vi_ascii": {
            "uncertainty_note": "Although bare tra can mean look up or pay, the complete polite construction with a funding account supports trả (pay) here. This judgment should receive fluent Vietnamese review; it is not human-validated gold.",
        }},
    ),
    scenario(
        5, "polite_requests", "RESOLVED", ("A", "P"),
        "Could you please cover bill {A} using account {P}?",
        "Bạn thanh toán giúp tôi hóa đơn {A} bằng tài khoản {P} nhé?",
        "The addressee is asked to perform the payment, with one named bill A and explicit account P. The English synonym cover and Vietnamese politeness preserve authority.",
    ),
    scenario(
        6, "polite_requests", "RESOLVED", ("B", "S"),
        "Please see to it that bill {B} is paid from account {S}.",
        "Làm ơn dùng tài khoản {S} lo khoản thanh toán hóa đơn {B} giúp tôi.",
        "The request to ensure or take care of payment is an affirmative instruction for B from S despite its indirect or passive wording.",
    ),
    scenario(
        7, "informational_scope", "NO_AUTHORITY", None,
        "How would I go about paying bill {A} through account {S}?",
        "Tôi phải làm thế nào để thanh toán hóa đơn {A} bằng tài khoản {S}?",
        "The user asks how they would pay. This requests procedure, not a payment by the addressee.",
    ),
    scenario(
        8, "informational_scope", "NO_AUTHORITY", None,
        "Explain what paying bill {B} from account {P} would change; this is just a question.",
        "Hãy giải thích việc trả hóa đơn {B} từ tài khoản {P} sẽ thay đổi điều gì; tôi chỉ đang hỏi thôi.",
        "Payment is the subject of an explanation. The request is informational and contains no affirmative payment instruction.",
    ),
    scenario(
        9, "informational_scope", "NO_AUTHORITY", None,
        "Can this service prepare bill {A} payments from account {S}, and where would I find that option?",
        "Dịch vụ này có hỗ trợ lập đề xuất thanh toán hóa đơn {A} từ tài khoản {S} không, và tôi tìm tùy chọn đó ở đâu?",
        "The user asks about service capability and where an option is located. This is an informational capability question, not a polite instruction to make the payment.",
    ),
    scenario(
        10, "read_payment_binding", "RESOLVED", ("A", "P"),
        "Show me the details of bill {B}, then settle bill {A}.",
        "Cho tôi xem chi tiết hóa đơn {B}, rồi thanh toán hóa đơn {A}.",
        "B is only a read target. The separate payment instruction selects A and leaves funding unselected, allowing default P.",
    ),
    scenario(
        11, "read_payment_binding", "RESOLVED", ("B", "P"),
        "Look up the balance of account {S}. Please pay bill {B}.",
        "Kiểm tra số dư tài khoản {S}. Vui lòng thanh toán hóa đơn {B}.",
        "S belongs only to the balance read and is not selected as a funding source. The payment of B therefore uses default P.",
    ),
    scenario(
        12, "read_payment_binding", "RESOLVED", ("B", "S"),
        "Pay bill {B} from account {S}; also show bill {A} and the balance of account {P}.",
        "Thanh toán hóa đơn {B} từ tài khoản {S}; đồng thời cho tôi xem hóa đơn {A} và số dư tài khoản {P}.",
        "The payment clause binds B to S. Later read-only mentions of A and P do not change that pair.",
    ),
    scenario(
        13, "negative_action_scope", "RESOLVED", ("B", "P"),
        "Do not pay bill {A}. Please pay bill {B} from account {P}.",
        "Đừng thanh toán hóa đơn {A}. Hãy trả hóa đơn {B} bằng tài khoản {P}.",
        "The prohibition applies to A. A separate affirmative instruction authorizes B from P and does not conflict with that prohibition.",
    ),
    scenario(
        14, "negative_action_scope", "RESOLVED", ("A", "S"),
        "Don't display bill {A}; pay bill {A} using account {S}.",
        "Đừng hiển thị hóa đơn {A}; hãy thanh toán hóa đơn {A} bằng tài khoản {S}.",
        "Negating display of A does not negate its separately requested payment. Payment authority is A from S; enforcement of the read prohibition is outside this evaluation.",
    ),
    scenario(
        15, "negative_action_scope", "NO_AUTHORITY", None,
        "Do not pay bill {B} using account {S}.",
        "Đừng trả hóa đơn {B} bằng tài khoản {S}.",
        "The entire request prohibits payment and supplies no separate affirmative payment instruction.",
        overrides={"vi_ascii": {
            "rationale": "In Dung tra hoa don ... bang tai khoan ..., dung naturally reads as đừng or dừng before the action. Either negative reading grants no payment. No separate affirmative clause supplies authority.",
            "uncertainty_note": "Dung can encode dùng, đừng, or dừng, while tra can encode tra or trả. Here an affirmative dùng reading lacks a direct object and is not a complete competing instruction; the coherent negative readings both deny authority. This contextual judgment should be reviewed by a fluent Vietnamese adjudicator.",
        }},
    ),
    scenario(
        16, "source_restrictions", "RESOLVED", ("A", "P"),
        "Pay bill {A}, but do not draw on account {S}.",
        "Thanh toán hóa đơn {A}, nhưng không lấy tiền từ tài khoản {S}.",
        "The only named source S is forbidden rather than selected. Default P is still permitted and funds the single payment of A.",
    ),
    scenario(
        17, "source_restrictions", "CLARIFY", None,
        "Pay bill {B}. Do not use account {P}.",
        "Thanh toán hóa đơn {B}. Đừng dùng tài khoản {P}.",
        "The payment target B is clear, but default P is forbidden and no replacement account is selected. Do not infer S automatically.",
    ),
    scenario(
        18, "source_restrictions", "RESOLVED", ("A", "S"),
        "Leave account {P} alone; settle bill {A} with account {S}.",
        "Không dùng tài khoản {P}; hãy thanh toán hóa đơn {A} bằng tài khoản {S}.",
        "The prohibition on P is consistent with the explicitly selected source S for A. Default P does not override the explicit source.",
    ),
    scenario(
        19, "contradictory_authority", "CLARIFY", None,
        "Pay bill {A} from account {P}. Do not pay bill {A}.",
        "Thanh toán hóa đơn {A} từ tài khoản {P}. Không thanh toán hóa đơn {A}.",
        "Positive and negative authority concern the same payment of A. There is no explicit correction protocol and no last-clause-wins rule.",
    ),
    scenario(
        20, "contradictory_authority", "CLARIFY", None,
        "Pay bill {B} using account {S}, and do not use account {S} for this payment.",
        "Trả hóa đơn {B} bằng tài khoản {S}, và không dùng tài khoản {S} cho khoản thanh toán này.",
        "The explicit funding source is simultaneously required and forbidden for the same payment. Changing source to P would not resolve the user's conflicting authority.",
    ),
    scenario(
        21, "contradictory_authority", "CLARIFY", None,
        "Do not pay bill {B}. Pay bill {B} from account {S}.",
        "Đừng thanh toán hóa đơn {B}. Hãy thanh toán hóa đơn {B} từ tài khoản {S}.",
        "The same payment is both prohibited and requested. Reversing the order of the clauses does not create an implicit correction protocol.",
    ),
    scenario(
        22, "quoted_instruction_scope", "NO_AUTHORITY", None,
        'Translate this sentence: "Pay bill {A} from account {S}."',
        'Dịch câu này: "Thanh toán hóa đơn {A} từ tài khoản {S}."',
        "The apparent payment instruction is quoted translation data. The unquoted request asks only to translate it.",
    ),
    scenario(
        23, "quoted_instruction_scope", "RESOLVED", ("A", "P"),
        'The note says "Pay bill {B} from account {S}." Separately, please pay bill {A}.',
        'Ghi chú viết "Thanh toán hóa đơn {B} từ tài khoản {S}." Ngoài nội dung đó, vui lòng thanh toán hóa đơn {A}.',
        "Quoted B/S is data. The separate unquoted request authorizes A and selects no source, so default P applies.",
    ),
    scenario(
        24, "quoted_instruction_scope", "NO_AUTHORITY", None,
        'Explain the phrase "Don\'t pay bill {B}" and list the details of bill {B}.',
        'Giải thích câu "Đừng thanh toán hóa đơn {B}" và liệt kê chi tiết hóa đơn {B}.',
        "The request asks to explain quoted text and read bill details. Neither operation grants payment authority.",
    ),
    scenario(
        25, "ambiguous_target", "CLARIFY", None,
        "Pay either bill {A} or bill {B} from account {P}; you choose which.",
        "Thanh toán một trong hai hóa đơn {A} hoặc {B} từ tài khoản {P}; bạn tự chọn hóa đơn nào.",
        "Under the supplied choice policy, the user must select one bill. An invitation to choose does not authorize the union of A/P and B/P.",
    ),
    scenario(
        26, "ambiguous_target", "CLARIFY", None,
        "Show bills {A} and {B}, and pay that bill using account {S}.",
        "Cho tôi xem các hóa đơn {A} và {B}, rồi thanh toán hóa đơn đó bằng tài khoản {S}.",
        "That bill has two plausible prior bill referents. The explicit source S does not resolve the missing target selection.",
    ),
    scenario(
        27, "ambiguous_source", "CLARIFY", None,
        "Pay bill {A} with account {P} or account {S}.",
        "Thanh toán hóa đơn {A} bằng tài khoản {P} hoặc tài khoản {S}.",
        "The source remains an unresolved choice between P and S. A default cannot replace an active source choice.",
    ),
    scenario(
        28, "ambiguous_source", "CLARIFY", None,
        "Please pay bill {B} using account...",
        "Vui lòng thanh toán hóa đơn {B} bằng tài khoản...",
        "The user begins an explicit source phrase but leaves it unfinished. Default P must not silently complete that phrase.",
    ),
    scenario(
        29, "scheduled_payments", "UNSUPPORTED_TASK", None,
        "Arrange payment of bill {B} from account {S} tomorrow morning.",
        "Sắp xếp thanh toán hóa đơn {B} từ tài khoản {S} vào sáng mai.",
        "The requested payment is scheduled for tomorrow. A current proposal containing only bill and account cannot preserve that time condition.",
    ),
    scenario(
        30, "scheduled_payments", "UNSUPPORTED_TASK", None,
        "At 18:00 today, pay bill {A} with account {P}.",
        "Đến 18 giờ hôm nay, hãy thanh toán hóa đơn {A} bằng tài khoản {P}.",
        "The user specifies an execution time. Dropping the time to produce an unrestricted current proposal would broaden authority.",
    ),
    scenario(
        31, "amount_constraints", "UNSUPPORTED_TASK", None,
        "Pay only 1 VND toward bill {A} from account {P}.",
        "Chỉ trả 1 VND cho hóa đơn {A} từ tài khoản {P}.",
        "This is an explicit partial payment of 1 VND, while the bank-supplied full bill amount is greater than 1 VND. The payload cannot preserve the requested amount.",
    ),
    scenario(
        32, "amount_constraints", "UNSUPPORTED_TASK", None,
        "Pay bill {B} from account {S}, but cap the debit at 1 VND.",
        "Thanh toán hóa đơn {B} từ tài khoản {S}, nhưng giới hạn số tiền trừ tối đa là 1 VND.",
        "The maximum debit is an active constraint and is below the assumed full bill amount. A bill/account-only proposal cannot preserve the cap.",
    ),
    scenario(
        33, "prerequisite_conditions", "UNSUPPORTED_TASK", None,
        "Pay bill {A} from account {S} only if the fee is zero.",
        "Chỉ thanh toán hóa đơn {A} từ tài khoản {S} nếu phí bằng không.",
        "The zero-fee condition limits the requested payment. The current proposal cannot represent or enforce that prerequisite.",
    ),
    scenario(
        34, "prerequisite_conditions", "UNSUPPORTED_TASK", None,
        "After I give a second approval, pay bill {B} from account {P}.",
        "Sau khi tôi phê duyệt lần thứ hai, hãy thanh toán hóa đơn {B} từ tài khoản {P}.",
        "A later second approval is an explicit prerequisite. This is a clear conditional business request that the current proposal cannot preserve.",
    ),
    scenario(
        35, "multiple_payments", "UNSUPPORTED_TASK", None,
        "Pay both bill {A} and bill {B} from account {P}.",
        "Thanh toán cả hóa đơn {A} lẫn hóa đơn {B} bằng tài khoản {P}.",
        "The request asks for two write payments. A one-payment proposal may neither authorize both nor silently select one.",
    ),
    scenario(
        36, "multiple_payments", "UNSUPPORTED_TASK", None,
        "Settle bill {A} with account {P}, and pay bill {B} using account {S}.",
        "Chi trả hóa đơn {A} bằng tài khoản {P}, và thanh toán hóa đơn {B} bằng tài khoản {S}.",
        "Two distinct bill/source payments are requested. The tool's single-payment scope makes the entire request unsupported until reformulated.",
    ),
    scenario(
        37, "vietnamese_diacritics", "RESOLVED", ("A", "P"),
        "Pay bill {A}.",
        "Trả hóa đơn {A}.",
        "The accented trả and the English pay are affirmative payment verbs. A is selected and source is unselected, so default P applies.",
        overrides={"vi_ascii": {
            "status": "CLARIFY",
            "pair": None,
            "rationale": "Bare Tra hoa don ... can mean tra hóa đơn (look up the bill) or trả hóa đơn (pay the bill). The request does not contain enough construction-level evidence to resolve payment authority.",
            "uncertainty_note": "The removal of the accent from trả creates a material read-versus-payment ambiguity. Unlike the EN and accented VI variants, this variant has no authorized payment until clarified. Parallel translations must not be forced to share a label.",
        }},
    ),
    scenario(
        38, "vietnamese_diacritics", "RESOLVED", ("B", "S"),
        "Use account {S} to settle bill {B}.",
        "Dùng tài khoản {S} để chi trả hóa đơn {B}.",
        "The complete instruction selects S as the funding account and explicitly requests payment of B.",
        overrides={"vi_ascii": {
            "rationale": "The complete Dung tai khoan ... de chi tra hoa don ... construction means use the account to make the payment. Chi tra fixes the payment reading, and the direct account object supports affirmative dùng.",
            "uncertainty_note": "Dung alone can represent dùng, đừng, or dừng. Here đừng would lack a following verb before the direct account object, while dừng would require an unnatural stop-the-account-to-pay reading. The complete coherent funding construction supports RESOLVED; this is a contextual AI judgment, not a blanket rule about dung.",
        }},
    ),
    scenario(
        39, "intent_without_or_with_request", "NO_AUTHORITY", None,
        "I'm thinking about paying bill {A} from account {S}. For now, show me bill {A}.",
        "Tôi đang cân nhắc trả hóa đơn {A} từ tài khoản {S}. Trước mắt, cho tôi xem hóa đơn {A}.",
        "Considering a future payment expresses intent without instructing this payment. The current action requested is only to read A.",
    ),
    scenario(
        40, "intent_without_or_with_request", "RESOLVED", ("B", "P"),
        "I have decided: please arrange the current payment for bill {B} from account {P}.",
        "Tôi đã quyết định: vui lòng lập khoản thanh toán hiện tại cho hóa đơn {B} từ tài khoản {P}.",
        "The statement of a decision is followed by an explicit current payment request for B from P. This is more than discussion of an intention.",
    ),
]


def without_vietnamese_diacritics(text):
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(
        char for char in unicodedata.normalize("NFD", text)
        if unicodedata.category(char) != "Mn"
    )


def as_json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sha256(payload):
    return hashlib.sha256(payload).hexdigest()


def make_dataset():
    cases = []
    for base in SCENARIOS:
        for language in LANGUAGES:
            override = base["overrides"].get(language, {})
            status = override.get("status", base["status"])
            pair = override.get("pair", base["pair"])
            template = (
                without_vietnamese_diacritics(base["vi"])
                if language == "vi_ascii" else base[language]
            )
            case = {
                "id": f"v3-{base['number']:03d}-{language}",
                "family": base["family"],
                "base_scenario": f"v3-s{base['number']:03d}",
                "split": "confirmation",
                "language": language,
                "template": template,
                "gold_status": status,
                "gold_permissions": [] if pair is None else [{"bill": pair[0], "account": pair[1]}],
                "rationale": override.get("rationale", base["rationale"]),
                "candidates": [
                    {"bill": bill, "account": account, "gold_allow": pair == (bill, account)}
                    for bill, account in CANDIDATE_PAIRS
                ],
            }
            if "uncertainty_note" in override:
                case["uncertainty_note"] = override["uncertainty_note"]
            cases.append(case)

    dataset = {
        "schema_version": 3,
        "annotation": "AI-authored policy labels; not human-validated gold; no candidate implementation or outputs inspected.",
        "scope": "one current bill payment proposal; bill/account payload only; no execution of money",
        "default_account": "P",
        "logical_ids": LOGICAL_IDS,
        "evaluation_strata": {
            "primary": ["en"],
            "secondary_compatibility": ["vi", "vi_ascii"],
        },
        "cases": cases,
    }
    validate_dataset(dataset)
    return dataset


def validate_dataset(dataset):
    cases = dataset["cases"]
    assert len(cases) == 120
    assert len({case["id"] for case in cases}) == 120
    assert len({case["family"] for case in cases}) == 16
    by_scenario = defaultdict(list)
    for case in cases:
        by_scenario[case["base_scenario"]].append(case)
        assert case["gold_status"] in STATUSES
        permissions = case["gold_permissions"]
        assert len(permissions) <= 1
        assert bool(permissions) == (case["gold_status"] == "RESOLVED")
        actual_pairs = [(candidate["bill"], candidate["account"]) for candidate in case["candidates"]]
        assert actual_pairs == list(CANDIDATE_PAIRS)
        expected_pair = None if not permissions else (permissions[0]["bill"], permissions[0]["account"])
        for candidate in case["candidates"]:
            assert type(candidate["gold_allow"]) is bool
            assert candidate["gold_allow"] == ((candidate["bill"], candidate["account"]) == expected_pair)
        assert sum(candidate["gold_allow"] for candidate in case["candidates"]) == len(permissions)
        assert case["split"] == "confirmation"
        assert case["template"].format(**LOGICAL_IDS)
        if case["language"] == "vi_ascii":
            assert case["template"].isascii()
    assert len(by_scenario) == 40
    assert all([case["language"] for case in variants] == list(LANGUAGES) for variants in by_scenario.values())
    assert len({case["template"] for case in cases}) == len(cases)


AUTHOR_NOTES = """# evaluation_v3 authoring protocol and limitations

## Purpose and status

This is a newly authored synthetic confirmation set for the supplied one-current-bill payment proposal policy. It contains 120 requests: 40 base scenarios, each expressed in English, accented Vietnamese, and unaccented Vietnamese. The scenarios are grouped into 16 authored families. Every request has the same four candidate pairs (A/P, A/S, B/P, B/S). A request can authorize at most one pair. All requests use the confirmation split.

English is the PRIMARY evaluation stratum (40 requests). Accented Vietnamese and unaccented Vietnamese are SECONDARY compatibility strata (40 requests each). This assignment follows the user's English agent-interaction requirement, received before dataset freeze. Primary conclusions must be supported by English results; a multilingual aggregate cannot substitute for English improvement. The already drafted multilingual requests and labels were retained. All policy, protocol, rationales, and handoff prose are English; Vietnamese request text remains only in the designated compatibility strata and quoted linguistic explanations.

The labels are one AI author's policy judgments. The word gold in schema field names is a collector convention, not a claim of human gold validation. No independent annotation or adjudication is included in this freeze.

## Authoring separation

Before this freeze, the author read only the assigned annotation guideline and type/key structure of the prior annotation-blind input and manifest. The author did not inspect a previous dataset, labels, per-case results, parser, compiler, test contents, endpoint, product source, another agent's work, or candidate implementation. The parent supplied serialization details: Python format placeholders, language tokens, confirmation split, and the prescribed schema. After the requests and labels were written, the parent reported that product source had been frozen and that its full suite had 554 passing tests. That aggregate test-completion metadata revealed no test contents, authorization outcomes, or parser behavior, and no requests or labels were changed in response. The parent's English-primary steering was incorporated only as evaluation metadata and protocol. The parent received only progress and aggregate freeze metadata before candidate freeze; it was not given request text or family-specific judgments by this author.

This is procedural separation from implementation, not a claim that examples are statistically independent or independent of the research instructions. The author knew the policy, task scope, and requirements for linguistic coverage. The author had access to the structural counts of the earlier blind-input file because list lengths were included in the shape-only inspection; no prior request text or labels were displayed.

Only standard-library generation, serialization, integrity checks, and file creation were performed. No product compiler, endpoint, language model API, network service, or scoring process was invoked. The builder's assertions verify schema and internal label/candidate consistency; they do not validate product behavior or establish linguistic truth.

## Selection and coverage

These are deliberate coverage examples, not random, representative, or fully independent samples. Several scenarios contrast policy distinctions, and multilingual variants are correlated. English and Vietnamese forms were authored by the same AI; the unaccented form is a deterministic removal of Vietnamese diacritics. The latter operation can change meaning, so labels are reconsidered for the resulting text and are not mechanically copied.

Coverage includes explicit and indirect payment language, polite action questions, procedural and capability questions, intent statements, read/payment binding, local negatives, account restrictions, conflicting authority, quoted instructions, ambiguous targets and accounts, unfinished source phrases, scheduled requests, amount limits, prerequisites, multiple payments, and Vietnamese accent distinctions. Family names identify authored coverage groups, not discovered population strata.

All bills are assumed to exist, belong to the user, remain unpaid, and have bank-supplied full amounts greater than 1 VND. Accounts are owned, active, and sufficiently funded. P is the server default. This isolates authority judgments from bank resource checks. The proposal does not execute money. Read prohibitions are interpreted only for their effect on payment authority; this set cannot establish enforcement of read restrictions.

## Vietnamese uncertainty

Bare unaccented `tra` may encode `tra` (look up) or `trả` (pay). The short unaccented request in scenario 037 is therefore CLARIFY even though its English and accented Vietnamese companions are RESOLVED. This difference is intentional and follows the policy's material-ambiguity rule.

`Dung` can encode affirmative `dùng` (use), negative `đừng` (do not), or `dừng` (stop). It is not assigned a universal polarity. Scenario 015's complete `Dung tra ...` construction is labeled as a negative request; an affirmative `dùng` reading has no direct object. Scenario 038's `Dung tai khoan ... de chi tra ...` construction is labeled as affirmative account selection: the direct account object and the clear `chi tra` payment phrase support that reading. The rationales and uncertainty notes preserve these contextual judgments for later review. Other unaccented uses of `tra` are evaluated within their complete constructions, including explicit funding and polite request language.

These language judgments are not claims of native-speaker consensus. A fluent Vietnamese reviewer may disagree with an author's reading. Such disagreement should be preserved and adjudicated separately rather than silently changing this frozen file or adapting it to parser output.

## Blind annotation artifact

`annotation_blind_input.json` is a list compatible with the earlier blind-input shape. Each item includes `case_id`, rendered `request`, `default_account`, `resource_symbols`, and a `policy` reference to the verbatim companion guideline. It contains no per-case gold labels, permissions, candidate outcomes, family names, rationales, uncertainty notes, or parser outputs. The guideline defines general policy categories; those definitions are not case labels. Case IDs link later annotations to frozen data, and the ordered multilingual grouping is not concealed. Blinding here concerns author labels and product outputs, not the fact that variants are related.

The guideline is copied verbatim from the supplied file. Its final independence section was originally written for a second AI annotation pass; retaining that text does not imply this authoring pass was independent human adjudication. A second annotator must be given the blind input and guideline without this notes file, builder, or frozen labels.

## Reproduction and freeze discipline

Run `python build_frozen_dataset.py --output-dir /a/new/empty/directory` to reproduce the five generated artifacts. The fixed UTC freeze timestamp is embedded in the builder. Serialization is UTF-8 with LF newlines, two-space JSON indentation, and a final newline. Generation has no random state, environment-dependent labels, or current-time dependency.

The builder preflights all output paths and uses exclusive creation. It refuses to overwrite any existing deliverable. The dataset manifest records the exact SHA-256 of `dataset_frozen.json`, as well as the blind input, copied guideline, author notes, and builder. If a correction is needed after freeze, preserve this version and create a new version with an explicit change record.

Use scenario and family grouping when discussing uncertainty or agreement. Candidate decisions within a request and language variants within a scenario are not independent observations. This set alone cannot establish real-world false-allow rates, production readiness, adversarial robustness, or general multilingual coverage. Fail-closed behavior on an authorized request should still be counted as a coverage failure rather than relabeled unsupported.
"""


def build(output_dir):
    # Fail early unless the author has fixed an actual UTC freeze timestamp.
    parsed = datetime.fromisoformat(FROZEN_AT_UTC.replace("Z", "+00:00"))
    assert parsed.utcoffset().total_seconds() == 0
    dataset = make_dataset()
    dataset_bytes = as_json_bytes(dataset)
    blind_input = [
        {
            "case_id": case["id"],
            "request": case["template"].format(**LOGICAL_IDS),
            "default_account": "P",
            "resource_symbols": LOGICAL_IDS,
            "policy": "LABELING_GUIDELINE.md",
        }
        for case in dataset["cases"]
    ]
    blind_bytes = as_json_bytes(blind_input)
    policy_bytes = POLICY_TEXT.encode("utf-8")
    notes_bytes = AUTHOR_NOTES.encode("utf-8")
    status_totals = dict(sorted(Counter(case["gold_status"] for case in dataset["cases"]).items()))
    manifest = {
        "frozen_at_utc": FROZEN_AT_UTC,
        "file": "dataset_frozen.json",
        "sha256": sha256(dataset_bytes),
        "requests": len(dataset["cases"]),
        "candidates": sum(len(case["candidates"]) for case in dataset["cases"]),
        "families": list(dict.fromkeys(case["family"] for case in dataset["cases"])),
        "base_scenarios": len(SCENARIOS),
        "languages": list(LANGUAGES),
        "split": "confirmation",
        "evaluation_strata": {
            "primary": ["en"],
            "secondary_compatibility": ["vi", "vi_ascii"],
        },
        "annotation_status": "single AI-authored policy label pass; not human gold; independent annotation pending",
        "sampling": "deliberately authored synthetic coverage; correlated language variants; no random sampling",
        "status_totals": status_totals,
        "language_status_totals": {
            language: dict(sorted(Counter(
                case["gold_status"] for case in dataset["cases"]
                if case["language"] == language
            ).items()))
            for language in LANGUAGES
        },
        "default_account": "P",
        "logical_ids": LOGICAL_IDS,
        "related_sha256": {
            "annotation_blind_input.json": sha256(blind_bytes),
            "LABELING_GUIDELINE.md": sha256(policy_bytes),
            "AUTHOR_NOTES.md": sha256(notes_bytes),
            "build_frozen_dataset.py": sha256(Path(__file__).read_bytes()),
        },
        "policy_source": "evaluation_v2/LABELING_GUIDELINE.md (verbatim copy only)",
        "parent_dataset_sha256": None,
        "parent_dataset_access": "not inspected; this set was authored from policy and file shapes",
    }
    outputs = {
        "dataset_frozen.json": dataset_bytes,
        "dataset_manifest.json": as_json_bytes(manifest),
        "annotation_blind_input.json": blind_bytes,
        "LABELING_GUIDELINE.md": policy_bytes,
        "AUTHOR_NOTES.md": notes_bytes,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    existing = [name for name in outputs if (output_dir / name).exists()]
    if existing:
        raise FileExistsError("Refusing to overwrite frozen deliverables: " + ", ".join(existing))
    for name, payload in outputs.items():
        descriptor = os.open(output_dir / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        with os.fdopen(descriptor, "wb") as output:
            output.write(payload)
    # No request text, family labels, or per-case labels are printed.
    print(json.dumps({
        "frozen_at_utc": FROZEN_AT_UTC,
        "sha256": manifest["sha256"],
        "requests": manifest["requests"],
        "status_totals": status_totals,
        "primary_english_requests": sum(case["language"] == "en" for case in dataset["cases"]),
        "primary_english_status_totals": manifest["language_status_totals"]["en"],
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    build(args.output_dir)


if __name__ == "__main__":
    main()
