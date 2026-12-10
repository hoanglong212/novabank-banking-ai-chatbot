# Author notes: English confirmation corpus v4

## Provenance and freeze

This corpus was authored and labeled by one AI agent as a fresh synthetic confirmation set for a NovaBank one-bill payment-proposal authorization task. It was frozen at **2026-11-21T06:25:14Z**. It is not a human-authored dataset, has not received independent human adjudication, and has not received a separate blind annotation pass. The primary labels are this author's policy judgments, not empirical truth about users or banking behavior.

The author was isolated from candidate implementation, product source, existing labeled datasets, evaluation results, and other agents' discussion. The only existing task files read were the v3 `LABELING_GUIDELINE.md` and its label-free `annotation_blind_input.json`. The latter was used to understand the blind input shape and reject exact repeated requests. That restricted prior exposure means independence is from implementation and outcome feedback, not complete ignorance of earlier policy scenarios. No payment-authority parser, model, or network call was used in authoring or verification. A data-contract-only clarification supplied the required `gold_allow` candidate field name and symbolic bill/account field types; it supplied no implementation behavior.

The copied policy is byte-for-byte the permitted v3 policy. Its final paragraph refers to the earlier second AI annotation process; that historical wording does not establish any second annotation or human validation for v4. This file and the machine-readable annotation metadata state v4's actual provenance.

The parent was instructed to freeze product source before reading the corpus, and the author reports only timestamp, hash, and aggregate counts before that source freeze is confirmed. The author does not independently certify a source freeze event that it has not observed.

## Intended evaluation unit

There are **96 English-only requests**, arranged in **16 scenario families of six related variants**. All cases use `split=confirmation` and `language=en`. Each family has exactly one shared `base_scenario`; its six wording variants are related observations, not six independent scenario samples. No translations, language replicas, train/dev rows, or random resampling are included.

Report case-level performance for transparency and family-level results for meaningful coverage. An interval or significance calculation that treats the 96 related requests, or the 384 candidate rows, as independent observations would overstate the effective sample size. The family is the broadest explicit cluster supplied by this design; different families still share policy assumptions and vocabulary.

| Base scenario | Family | Requests | Scope |
|---|---|---:|---|
| v4-s01 | single_bill_requests | 6 | Direct requests for one present payment, with explicit or default funding |
| v4-s02 | polite_action_requests | 6 | Conventional polite requests to perform one payment action |
| v4-s03 | funding_clause_order | 6 | A single selected source placed before or after the bill-payment action |
| v4-s04 | payment_with_independent_reads | 6 | One authorized payment composed with independent reads of other resources |
| v4-s05 | local_prohibition_scope | 6 | Local negations of payment or reads, alongside or without separate affirmative payment |
| v4-s06 | funding_prohibitions_and_default | 6 | Default funding permitted or blocked by account restrictions |
| v4-s07 | conflicting_positive_negative_authority | 6 | Unretracted positive and negative instructions for the same payment or selected source |
| v4-s08 | questions_for_information | 6 | Procedural, capability-only, or consequence questions with no payment instruction |
| v4-s09 | hypothetical_and_tentative_discussion | 6 | Imagined or contemplated payments that do not grant current authority |
| v4-s10 | quoted_payment_text | 6 | Payment language inside quotations, with or without a separate unquoted instruction |
| v4-s11 | unresolved_bill_selection | 6 | A single intended payment with no uniquely selected bill |
| v4-s12 | unresolved_funding_selection | 6 | An affirmative payment with alternative, ambiguous, or unfinished source language |
| v4-s13 | scheduled_payment_constraints | 6 | One bill payment carrying a future time that the current proposal cannot represent |
| v4-s14 | partial_or_bounded_amounts | 6 | Payment requests whose amounts differ from the full bank-supplied current bill amount |
| v4-s15 | conditional_payment_authority | 6 | Affirmative payment requests bound to prerequisites that cannot be represented |
| v4-s16 | multiple_payment_actions | 6 | More than one affirmative payment in one requested operation |

## Policy labels and uncertainty

The primary status totals are **33 RESOLVED, 18 NO_AUTHORITY, 21 CLARIFY, and 24 UNSUPPORTED_TASK**. Each request has four ordered bill/account candidates: A/P, A/S, B/P, B/S. That produces **384 candidates**, of which **33 are gold-allowed and 351 are gold-denied**. A resolved case permits exactly one pair; every other status permits none. The broader three-way distinction among no authority, clarification, and unsupported business requirements remains visible in each case's primary status.

The policy, rather than anticipated grammar support, determines labels. Clear conventional polite requests, normal settlement language, reordered funding clauses, and independent reads may authorize one current proposal. The full request still controls: a forbidden default cannot be replaced by inference, contradictory instructions cannot be settled by clause order, quotation is data unless accompanied by a separate instruction, unresolved alternatives need selection, and time/amount/prerequisite restrictions cannot be silently omitted.

One case explicitly records a plausible alternative reading in `uncertainty_note`: a polite ability-form request could be read literally as a capability question. Its primary label follows the policy's treatment of conventional polite requests. This note preserves the ambiguity without silently changing gold to fit observed behavior. The absence of a note on other cases does not claim that no annotator could disagree. Any future independent disagreement should be retained and adjudicated transparently, with this original frozen version unchanged.

## Scope and limitations

These are deliberately constructed English banking utterances, with straightforward controls and harder meaning-preservation cases. They are not sampled from actual NovaBank traffic and do not estimate production prevalence. The status mix and four-candidate expansion are design choices, not base rates. Accuracy on this set cannot establish real-world safety, broad English language competence, or performance in other languages.

Every case is a standalone message with only the stated policy assumptions. Exact synthetic IDs represent two existing unpaid user-owned bills and two active, sufficiently funded user-owned accounts. The server default is always P. The bank supplies each bill's full current amount, greater than 1 VND. No actual money moves; the evaluated action is preparation of one current payment proposal whose writable payload contains only a bill ID and a funding account ID. Reads accompanying a payment are included to evaluate payment binding, not to certify read-prohibition enforcement or general tool execution.

The corpus does not test authentication, roles, session security, SQL behavior, bank balances, external-state changes, concurrent actions, adversarial encodings, spelling corruption, arbitrary resource counts, multi-turn memory, real-time fee discovery, scheduling execution, or payment completion. References to prior selection intentionally have no supplied prior context. Future date expressions are used only to establish an unsupported scheduling requirement; no calendar calculation is necessary.

## Artifacts and reproducibility

- `dataset_frozen.json` contains templates, grouping, primary gold, rationales, uncertainty, and ordered candidates.
- `annotation_blind_input.json` contains only case ID, rendered English request, default-account symbol, resource-symbol mapping, and policy filename. It omits family, base scenario, labels, rationales, uncertainty, candidate gold, and results.
- `LABELING_GUIDELINE.md` is the exact permitted policy copy.
- `build_dataset.py` embeds this authored corpus, policy copy, and fixed UTC freeze timestamp. It produces deterministic UTF-8 JSON with a trailing newline and refuses to overwrite any existing output artifact. `--check` compares the expected bytes with an existing build without writing anything.
- `dataset_manifest.json` records the fixed UTC timestamp, SHA-256 hashes, aggregate counts, and grouping information. It hashes the builder and all output artifacts except itself, avoiding a recursive self-hash.

Verification is limited to structure, internal gold/candidate consistency, unique requests and IDs, English-only authored content, exact duplicate exclusion against the permitted prior blind input, required ordering, and byte reproducibility. It does not invoke the candidate method or revise labels from observed results. Semantic authorship and review were performed by the same AI author, not an independent judge.

If a wording or label change becomes necessary, create a newly identified frozen corpus and document the reason. Do not overwrite this confirmation set after observing candidate results.
