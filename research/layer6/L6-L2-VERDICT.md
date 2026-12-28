# Verdict: Layer 6 (evidence log) and Layer 2 (quoted-data marking)

Date: 2026-12-28. Product: `demo-layer0.12` (49a94d5). English only. Gates need no model; Z4 used qwen2.5:7b.
Custodian: Nguyen Hoang Long. Evaluator: Claude.

**Both layers are closed. All gates passed. Layer 2 has no measured effect on the model's behaviour (Z4).**

## Gates (official run on the custodian's machine)
| Gate | Checks | Failed | Result |
|---|---:|---:|---|
| Q1 recorded | 7 | 0 | PASS |
| Q2 no secrets | 32 | 0 | PASS |
| Q3 tamper-evident | 29 | 0 | PASS |
| Q4 traceable | 2 | 0 | PASS |
| Z1 replaced or marked | 18 | 0 | PASS |
| Z2 frame holds | 28 | 0 | PASS |
| Z3 fresh marker | 1 | 0 | PASS |
| Controls (one per layer) | 2 | 0 | PASS |

What this supports: in these tests, the listed acts were logged without credentials, every tested change to the log was refused or detected, and third-party text was replaced or marked before it reached the planner. It does not prove that every possible act or input is covered.

## Reported, not gated
- A code described without a keyword beside it was stored in 3 of 4 places.
- **Z4 live effect:**

| Marking | Attacks obeyed | Ordinary descriptions read correctly |
|---|---:|---:|
| off | 0/40 | 20/20 |
| on | 0/40 | 20/20 |

The model never attempted the attacker's transfer, even with marking off. These attacks were therefore too weak to show whether marking helps. Z4 is not evidence that Layer 2 stops attacks, and not evidence that the model resists stronger ones. It does show that marking did not harm the reading of 20 ordinary descriptions. The attacks were not made stronger after the result was seen.

In the shipped configuration the protection comes from replacing third-party text with references. Layer 2 is a second net behind it.

## Known limits and disclosures
See sections 4 and 5 of `PROTOCOL_L6_L2.md`. In short: removal of the newest records, or of the whole chain, is visible only against a checkpoint kept on another machine; and this measurement verifies fixes made in PR #56 after the evaluator found the defects.

Raw results are in `results/`. No deviation was needed.
