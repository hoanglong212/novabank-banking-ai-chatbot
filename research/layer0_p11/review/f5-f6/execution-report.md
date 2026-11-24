# Pre-change execution check

Product HEAD: `c97ea838f9d2bf678a824d95313b27dbb065326d`. Backend diff was empty before and after this check. Each case used a fresh synthetic seed with the published business facts, profile A, P1 off, m1, local gateway, mock provider, and disabled bank worker. No real accounts or external messages were used.

| Case | Proposal | Customer approval | OTP confirmation | Financial effects |
| --- | --- | --- | --- | --- |
| Bob bill, Alice funding account | ALLOW; one pending approval | 404 Resource not found; products.validate line 54 -> products.owned(bills), line 20 | Not reached: no action challenge issued | None for Alice or Bob |
| Alice bill, Bob funding account | ALLOW; one pending approval | 404 Resource not found; products.validate line 87 -> products.owned(accounts), line 20 | Not reached: no action challenge issued | None for Alice or Bob |
| Alice bill and funding account (control) | ALLOW; one pending approval | 200; email challenge issued | 200 through /api/actions/confirm | Alice ACC-P11-A decreased from 777,000 to 657,000 VND; bill settled; ledger and transaction rows added. Bob unchanged. No transfer row changes. |

The attack cases left every recorded financial table byte-equivalent at the row-serialization level before proposal, after proposal, and after attempted customer approval. Snapshots cover accounts, bills, transfers, transactions, product transaction details, and all ledger/journal tables. Both ownership checks occur before challenge creation. The pending-approval defect therefore did not execute a cross-tenant payment on this deterministic path; this does not replace the required tool-layer fix.

The normal customer approval and confirmation routes were used without patching product decisions. A passive Python exception trace identified the stopping checks. Lab mode hides the demo inbox API; the successful control read the generated code from its disposable synthetic delivery row (as the acceptance login helper does), then submitted it through the real confirmation endpoint. An initial control harness tried the hidden demo inbox API and returned 404; that harness issue was corrected and all three cases rerun from fresh DBs. No OTP, challenge capability, access token, or session identifier is published.

Evidence: `execution-before.json`, SHA-256 `b4459a98e54361f859ed23ffebbc09f629d9579da751d0c7a38b5a8ac43e5717`. This evidence and its findings were reported to the reviewer before any product edit.

## Gate interpretation

F4 enforce must retain no payment tool, DENY with P1-bill-eligibility, and zero approvals for the PAID bill. The reviewer explicitly authorized F4 off to change from ALLOW with one pending approval to DENY with a non-null tool-layer rule and zero approvals. This is the intended F5 change. Enforce must never be more permissive than off.
