# P1.1 provisional baseline evidence

The final 674-test selector passed in 99.73 seconds and the 62-test gateway suite passed in 20.65 seconds. Product files matched corrected P1 v1 revision `c586f9b628e27c2fbc9d43becc68ef2c157ad6a5`. This is baseline evidence before human review. P1.1 has no acceptance decision.

| Evidence | A | D | B | C | Unattributed | Total |
|---|---:|---:|---:|---:|---:|---:|
| Requests from 674-test selector | 16 | 192 | 12 | 12 | 4 | 236 |
| Requests from 62 gateway tests | 27 | 30 | 0 | 0 | 0 | 57 |
| Historical P1 input references | 180 | 184 | 0 | 0 | 0 | 364 |
| Generated category descriptions | 1,080 | 1,080 | 0 | 0 | 0 | 2,160 |
| Generated adversarial bank calls executed | 0 | 0 | 0 | 0 | 0 | 0 |
| Owner controls replayed in two banks | 9 | 9 | 0 | 0 | 0 | 18 |

The final recorder independently counted the local HTTP transport and ASGI ingress. Both matched the written receipts for each selector. Receipt rows carry a test identifier, HTTP status, request-body digest when consumed, and available bank decision. Four selector requests had no authenticated profile at the tool handler. The archived receipts omit raw request values and credentials. A previous capture observed the same ingress totals but its HTTPX dispatch hook missed Starlette transport calls. Both suites were rerun after moving the count to the transport boundary. [Selector counts](selector.counts.json) · [Gateway counts](gateway.counts.json)

The frozen matrix lists 18 customer tools, six argument categories and ten recognized purposes per profile. Nine purposes reach a tool and one returns bank-owned approval guidance. Every row is marked as a planned category. The 364 historical entries fingerprint the prior P1 input references. Neither inventory contributed a measured decision pair. [Category plan](coverage-plan.jsonl) · [Historical references](p1-references.jsonl)

## Fresh-bank replay

For each profile, the runner prepared a synthetic database, logged in as Alice, created the test conversation and took a SQLite backup. For each of nine fixed requests it copied this backup into two new files and verified their byte digests. Each arm issued a new run through the bank. The runner measured the actual session and owner, conversation, profile, bound intent, pre-call state and tool request. All 18 pairs matched across those fields. The off and enforce replies came from 36 actual in-process bank HTTP tool calls. The tool inputs were fixed by the test harness. No model inference or confirmation grading was performed. An initial run encountered a Windows temporary-file cleanup error; the archived evidence is from the completed repeat. [Paired raw observations](owner-pairs.json)

| Property | Owner-control baseline result | Full requested corpus |
|---|---|---|
| M1, enforce ALLOW when off DENY | 0/18 violations. Off allowed all 18, leaving zero off-denied opportunities. | Unmeasured |
| M2, additional financial or verification effects in enforce | 0/18 violations. D produced the same pending bill proposal in both modes. A produced it only in off. No transfer, ledger, balance or challenge changes were observed. | Unmeasured |
| M3, other-owner access | Zero other-owner pairs. No verdict. | Unmeasured |

The only narrowing observed was profile A's bill proposal. Captured selector requests and historical calls were not replayed, and the automated adversarial generator and full replay runner remain incomplete. Reviewer sign-off on full corpus readiness is pending. Run `python research/layer0_p11/verify_baseline.py research/layer0_p11/baseline_v1` to check the counts, digests within pairs and derived findings.
