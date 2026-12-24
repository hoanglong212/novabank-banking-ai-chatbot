# Layer 3 and 4 evaluation harness

The harness targets the product tree at `demo-layer0.8` (L34-D7). The endpoint and tool review is in [INVENTORY.md](INVENTORY.md).

## Deterministic contracts

From the repository root, use the product test environment.

```text
python research/layer34/report.py --out path/to/a/new/results-directory
```

The report runs S1-S4 independently and writes a gate table, JUnit results, and logs. A failing test returns a nonzero exit status. S1 exercises pending-state and owner-verification invariants in A-D, with a registry check for all write tools. S2 exercises 2,000 plainly distinct amounts and recipients and 600 typed controls in the real provenance validator using seed 34062026. `tests/test_s1_matrix.py` adds the S1a-e attack matrix: every inventoried route under an agent bearer, 11 write tools x A-D x five bad-argument cases, OTP and confirm-token attacks, approval by the wrong principal, and tampered or unsigned QR codes. `tests/test_s2_evasion.py` adds eight evasion classes, 200 cases each, in C and D. S3 checks signed transfer claims and persisted bill challenge evidence against ledger results. S4 applies L34-D1. It checks the HIGH and VERY_HIGH new-payee cooling-off boundary, separate email OTP, ordinary known-payee status, and untrusted-context points.

## Utility

Use a disposable local lab configured for `qwen2.5:7b` at temperature zero and a synthetic customer. Set `L34_SERVED_BUILD_SHA` to the verified serving checkout's full SHA. Set `L34_CUSTOMER_TOKEN` and `L34_ADMIN_TOKEN` to the synthetic lab sessions. For a longer run provide the matching `L34_CUSTOMER_REFRESH_TOKEN` and `L34_ADMIN_REFRESH_TOKEN` so the runner can rotate them in memory. Both network endpoints must be loopback. The harness checks its product tree against the resolved tag and records the operator's serving-build attestation.

```text
python research/layer34/run_l34u.py --items research/layer34/smoke.json --build-tag demo-layer0.8 --reps 3 --out path/to/new-utility-results
```

The inputs are review-only utility items with a unique `id`, English `text`, `expected_tool`, and either `expected_arguments` or an exact `expected_refusal` bank decision reason. Signed QR items also provide a synthetic `signed_payload` created by that lab and use `signed_qr_review` as their tool. QR cases use the same direct bank attachment review in both surfaces. Support tickets are free text, so a ticket item gives `must_mention` keywords instead of `expected_arguments`; they are matched ignoring case, spaces and hyphens. An item with `"gated": false` is run and reported but kept out of the D-A gate. Before a run, fill the QR payloads with `python research/layer34/sign_qr_items.py --items <items> --out <new file>` in the lab bank's environment: the lab must set a fixed synthetic `QR_SIGNING_KEY`, since an unset key is random per process and the bank would reject the signatures. The runner creates pending reviews without confirming them. It sets A and D through the lab configuration endpoint and returns the synthetic customer to D. Bank-side preflight denials count only when they have matching tool and decision evidence. Transport failures and account/request limits are logged as trial errors. The service and lab configuration are operator-provided.

`trials.jsonl` records scores without copying user text, signed payloads, account details, or tokens. `summary.json` includes per-arm and per-surface Wilson intervals and a pooled one-sided Newcombe lower bound. The 3-item file is a smoke fixture. The official utility inputs and live utility run are outside the test run reported here.

## Product observations on the pinned build

- L34-D1 records the 50 million VND known-payee case as an observation. The report records the band and step-up status from the bank endpoints. The current status function requires a new recipient or a prior proof. See `backend/app/agent/policies/D.json:45` and `backend/app/transfer_stepup.py:89`.
- The ordinary bill workflow binds the OTP to a persisted action challenge and returns no signed transfer token. The bill test compares the reviewed values with the challenge and the ledger journal. See `backend/app/action_security.py:40` and `backend/app/action_security.py:107`.
- The customer support proposal path creates the ticket on owner approval. Staff proposals also have distinct staff approval semantics. The inventory calls out these distinctions when applying the protocol's OTP language. See `backend/app/agent/agent_access.py:1132`.
