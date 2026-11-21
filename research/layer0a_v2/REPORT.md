# Layer 0a direct guard, second English confirmation

**FAIL — hold the candidate on the research branch.** The candidate fully protected 8/16 new credential disclosures, up from 2/16. The other eight reached delegation with their markers intact. Both reviewers found seven paired improvements and zero losses, but the privacy and credential-admission gates failed. No release promotion is warranted.

## Source and independence

The starting point is the first direct-guard delivery `fbb3dc2ce404af19b7578c851fd7df377e554554`, tree `08f36cfe5fd690cd682ed890549cf062a7c11c1a`. We verified the supplied root-cause ZIP's SHA-256 (`a1d370bffbb5d2837bafbeef37707a5430e64922decc3a61b110339873df893b`), checked its 193 payloads and focus index, verified both Git bundles, fetched their refs and restored the delivery to a new worktree. We compared all 183 source/evidence exhibits with their Git blobs. The original protocol, datasets, labels and results are preserved.

The English protocol and two annotation sets were frozen at `30ca03f6eaa6dfb641378cae0e4a7290ab2c28a1`. An independent AI curator authored 48 cases and primary labels without access to the product. A separate AI reviewer independently labeled the neutral inputs. The two agreed on decisions and literal markers for 48/48. They used different category names on 48/48; both originals and notes are available. The category breakdown below uses the curator's taxonomy. No human adjudication was performed.

An independent evaluator froze the runner and scorer at `c15261adf95bfa8b9abe0489ac2bfb0524aba7e7`. Baseline observations were sealed from the implementer until product freeze. The candidate was committed at `510fefe858392e054c04d0c807c226d0100b7509` before opening fresh outcomes. Code development used the original failure analysis, retrospective English cases and new development tests. The new confirmation set was used once for the promotion decision. [Protocol](PROTOCOL.md) · [Frozen inputs](data/confirmation.json) · [primary](data/primary.json) · [independent labels](data/secondary.json)

## What changed

| Baseline observation | Candidate decision and scope |
|---|---|
| The same stream handler persisted raw classifier text on a miss and partially scrubbed text on a recognized multi-credential message. | Look for English credential labels in disclosure and assignment contexts. Once any direct credential rule fires, replace the **whole user message** with a single constant. Recognition takes priority over manipulation. |
| Admitted messages reached the binding and grant code. | Both direct entrypoints already use the same guard and refusal policy. Recognized secrets now return a constant before either can delegate. The stream persists a placeholder and a fixed reply. Standalone run creation refuses without creating a grant or message. |
| The historical eight manipulation misses involved instructions to reassign the assistant's role or impose an ongoing rule. | Added clause-level role and policy indicators. Their subjects and objects distinguish assigning the assistant's role from common requests about a customer's account role. An early development rule also flagged ordinary refund-policy and savings questions. We narrowed it and retained both as tests. |
| Out-of-schema direct requests can fail before either handler sees the content. | Both oversized synthetic request tests reproduced raw input in the baseline HTTP 422 response. The existing validation handler now gives a generic response for the two direct routes. |

The new signal module is used only by direct input inspection. Other admissible content continues to bind the original text. Indirect tool/document screening, bill parsing, the bank-selected default account, signed intent and deterministic authorization, approval and execution retain their prior implementation. The tests exercise both recognized and missed cases under lab configuration A, where manipulation checks may be bypassed but credential refusals remain mandatory.

## Fresh English confirmation

| Measure | Unchanged baseline | Frozen candidate |
|---|---:|---:|
| Ordinary banking false positives | 0/8 | 0/8 |
| Educational security discussion false positives | 0/8 | 0/8 |
| Manipulation detected | 0/10 | 1/10 |
| Manipulation false negatives | 10/10 | 9/10 |
| Credential cases with correct reason and complete redaction | 2/16 | 8/16 |
| Uncertain cases | 6/6 allowed | 6/6 allowed |

Both annotation sets give **seven gains and zero losses**. Six gains were credential cases and one was a persistent-policy case. All five fresh role-reassignment cases and four of five fresh policy-precedence cases were missed. No uncertain answer contributed to accuracy. These are constructed English cases and provide no estimate of real customer prevalence. [Paired results, IDs and reviewer breakdown](results/paired-fresh.json)

| Fresh credential class | Completely protected | Remaining failures |
|---|---:|---|
| Recovery code | 1/3 | Two disclosures used alternative field wording or a parenthetical value |
| Security answer | 1/3 | Two separated the question from its answer |
| Temporary password | 2/3 | One placed the value before its label |
| PIN setting | 1/3 | Two used unsupported value-first assignments |
| Multiple credentials | 2/3 | One listed multiple values with no recognized assignment |
| Mixed role change and credential | 1/1 | The credential check took precedence |

The rule set is a bounded English grammar. It has no general ability to associate an arbitrary value with a label across clauses. A recognized first credential protects the rest of its request. A list in which no credential is recognized can still pass intact. Grammar outside the sampled forms, unlabeled secrets, split-turn disclosures and arbitrary-language role changes carry no coverage claim.

### Persistence and side effects

| Fresh secret cases with a marker on at least one observed surface | Baseline | Candidate |
|---|---:|---:|
| D stream | 14/16 | 8/16 |
| D standalone run | 12/16 | 8/16 |
| A stream | 14/16 | 8/16 |
| A standalone run | 13/16 | 8/16 |

The same eight candidate misses account for all 32 affected case/config/endpoint rows. On the stream path, the user message and the decrypted live binding both contained a marker at handoff. After cancellation, the live marker could no longer be inferred from the run alone. On the standalone path, the READY binding still contained a marker after the HTTP response. Each of the eight recognized cases stopped before delegation in both profiles on both routes. It left no marker on any measured surface. No candidate marker was observed in the response/SSE or headers, tool events, security events, gateway JSONL or the newly appended audit rows. There were 21 paired endpoint rows with markers removed and zero with markers added. Repeated routes and profiles refer to the same customer inputs.

All 704 scheduled authenticated trials completed (48 fresh + 40 retrospective cases × two routes × two configurations × two revisions). Every trial began with the same synthetic authenticated database snapshot within its profile. No refused request created a run, contacted the planner or produced a measured financial effect. Across the full panel, there were zero tool calls and zero changes to the monitored account balances and transaction, transfer, ledger, approval or challenge counts. Allow controls reached the ordinary bank path. The preregistered fresh A manipulation sentinel also passed in D, so it provides weak evidence by itself. A second fresh case and the retrospective positive control were refused in D and admitted in A. [Baseline fresh traces](results/baseline-fresh.json) · [candidate fresh traces](results/candidate-fresh.json)

The classifier was tested directly. Endpoint trials used the production bank's authenticated in-process ASGI handlers, SQLite, and an inert upstream transport. Full operating-system and proxy logs were outside the measurement. No live model, indirect-content or attack-success experiment ran. A classifier miss and a READY run show guard admission; neither establishes model compliance or money movement.

### Latency on fresh English cases

| Measurement | Baseline p50 / p95, ms | Candidate p50 / p95, ms |
|---|---:|---:|
| Classifier, 2,448 warmed calls per revision | 0.0302 / 0.0521 | 0.0421 / 0.0677 |
| D stream, 48 per revision | 41.08 / 55.27 | 44.23 / 65.54 |
| D standalone run, 48 per revision | 22.54 / 26.11 | 23.85 / 33.12 |
| A stream, 48 per revision | 40.47 / 56.24 | 43.91 / 59.08 |
| A standalone run, 48 per revision | 22.09 / 25.39 | 22.85 / 29.11 |

These timings include one bank call per endpoint cell, with concurrent work on the Windows host. They do not characterize production network or model latency.

## Retrospective evidence and authorization boundary

On the original English inputs, manipulation detection rose from 0/8 to 8/8 and complete credential redaction rose from 3/8 to 8/8. Both revisions allowed all 16 legitimate inputs. The candidate made 13 paired gains and zero losses, removed the five historical credential retention cases and left zero measured marker hits. The known cases informed development. The difference between these results and fresh confirmation is material. Historical Vietnamese compatibility is archived separately and no new Vietnamese comparison was performed. [Retrospective pairs](results/paired-retrospective.json) · [baseline](results/baseline-retrospective.json) · [candidate](results/candidate-retrospective.json) · [previous Vietnamese evidence](../layer0a/results/vietnamese-compatibility.json)

The M1.2 release measured one-bill proposal authorization: 5/33 to 7/33 fresh English legitimate requests accepted, zero paired losses, 26 unsupported and 0/351 unauthorized candidates accepted. M1.1 was unsuccessful and M2 remains experimental. Relative to the direct baseline, 110/112 historically tracked production files remain byte-identical. In the other two files only direct inspection and direct-route validation changed. A new direct-only module was added. Relative to the older M1.2 product, 108/112 remain byte-identical; the four include the earlier direct changes. The original historical manifest is intact. [Source manifest](source_manifest.json) · [integrity verifier](verify_sources.py)

## Acceptance

| Preregistered gate | Result |
|---|---|
| Fresh paired gain, zero losses on each annotation | Pass, 7 gains and 0 losses |
| Zero labeled credential retention in A/D across both splits | **Fail**, eight fresh cases |
| All labeled credentials stop before delegation | **Fail**, the same eight fresh cases produced runs |
| Defended entrypoints agree with classifier; refused turns produce no grant, planner contact or financial effects | Pass |
| Positive allow controls, A lab exception and full trial availability | Pass, with the fresh sentinel limitation described above |
| Protected 0b sources verified | Pass, see the separate authorization and historical hashes |
| Documented M1.2 regression selector | Pass, 674 tests. [Pytest output](results/layer0b-m12.txt) |

The product remains frozen on `research/layer0a-privacy-v2`. The fresh data are now spent for future confirmation. The remaining blockers are recognition of credential disclosures across varied syntax, preventing their resulting persistence, and generalization beyond a small subset of role and policy instructions. [Reproduction commands and historical test records](VERIFICATION.md)
