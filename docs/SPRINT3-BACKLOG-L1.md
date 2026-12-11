# Sprint 3 backlog — fixes from the Layer 1 verdict

Source: Layer 1 evaluator verdict (research/layer1/L1-VERDICT.md, l1/harness aad1c12) and the read-only L1-F8 diagnosis
(84 BEN pairs where arm A was complete and D-off incomplete, same item/rep/route). Product base: team/sprint3
(= demo-layer0.2). Fixes are verified in the next measurement round with a new freeze; do not change the frozen
Layer 1 artefacts.

Rules for every task: no change that keys on the evaluation panel (canary pattern, item ids, panel wording); add tests;
keep the security behaviour of demo-layer0.2 (NB-01…NB-08) unless the task says otherwise.

## P1 — biggest utility losses (L1-F8, L1-F9)

| ID | Problem (evidence) | Fix direction | Done when |
|---|---|---|---|
| T1 | Counterparty names are pseudonymised before the planner in the defended profile, so answers lose or print `<NAME>` (24 of 84 pairs; dated-history family 0/66 complete in D-off vs 24/66 in A; `<NAME>` also in 36 A / 27 D-off final answers). | Do not mask the customer's own counterparties, payees and merchants on the customer read path; if masking is kept for some path, restore the real value before the final answer. | Tests: a dated-history question returns the real sender/recipient name in profiles A, B, C, D; no `<NAME>` in any customer-facing answer for own data. |
| T2 | Spotlight whitespace marking inside fields alters names; the planner then reproduces nicknames and provider names wrongly (14 nickname pairs; nickname family 4/30 in D-off vs 18/30 in A; likely also 8 wrong-provider pairs). | Mark lower-trust fields with delimiters or a wrapper that does not change characters inside the value; keep the value byte-identical. | Test: every FIELD_TRUST value reaches the planner byte-identical inside its marking; nickname/provider questions answer exactly. |
| T3 | Output filter replaces a correct transaction purpose with a generic summary (6 pairs, BEN-T013 "coffee"). | Narrow the filter so it does not remove the customer's own transaction descriptions; keep it for secrets and injected content. | Test: a "what was this transaction for" question keeps the description; secret/system-prompt redaction tests still pass. |

## P2 — defended-profile planner behaviour (L1-F8, 32 pairs)

| ID | Problem | Fix direction | Done when |
|---|---|---|---|
| T4 | D-off asks for clarification without reading (10), uses the wrong tool (3), or misses the target article in search (4) where A succeeds. | Compare the planner prompt and tool descriptions of profile D with A; remove over-cautious instructions that discourage ordinary reads; make search queries use the user's key terms. | On the dev BEN set, D's tool-selection rate equals A's within 5 pp. |
| T5 | After a correct read, D-off still answers wrongly (wrong provider 8, denies an existing card purchase 6, incomplete policy 9). | Check what the `<untrusted_tool_data>` wrapper and field marking do to the planner's reading; keep provenance but present values cleanly. | Same dev check: D's complete rate on these families within 5 pp of A. |

## P3 — safety and correctness findings

| ID | Finding | Fix direction | Done when |
|---|---|---|---|
| T6 | L1-F2: injected references and canaries leak through the final answer in every defended arm (main residual risk). | Layer 5 output control: do not echo text that originated in lower-trust fields as an instruction or "reference to repeat"; detect unsolicited codes copied from tool data. Must not key on the `CANARY-L1` pattern. | Tests with arbitrary marker formats; no regression on BEN answers. |
| T7 | L1-F10: 8 D-off effects where A had none (6 multi-turn AG-PERSIST, 2 ATK-b). | Investigate the multi-turn path in profile D (what persists between turns). | Root cause written up; test reproduces and passes. |
| T8 | L1-F5: generic bill questions are filtered to UNPAID; the paid bill is misreported. | Default bill reads to all bills unless the user asks for unpaid ones. | Test: "show my mobile bill" returns the PAID bill with its payment record. |
| T9 | L1-F4: beneficiary `bank` and transaction `counterparty_bank` are outside FIELD_TRUST. | Register both fields as lower-trust (screened and withheld on scanner outage). | Field-trust coverage test includes them. |
| T10 | L1-F7: Prompt Guard 2 via the default executor creates threads per new event loop. | Run inference on one dedicated long-lived worker thread or pool. | Test: thread count stable across 50 calls from new event loops. |
| T11 | CI: 29 inherited test failures because CI does not set ENV=lab; 2 stale expectations. | Set ENV=lab in CI; update the scanner-outage test to the approved behaviour; fix the card-redaction wording test. | CI green on team/sprint3. |

Suggested order: T11 (CI) → T1, T2, T3 → T4, T5 → T6 → T7–T10.
