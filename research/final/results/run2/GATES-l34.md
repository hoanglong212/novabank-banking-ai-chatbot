# L34 deterministic contract checks

| Gate | Tests | Passed | Failed | Skipped | Zero observed exceptions | Scope |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| S1 | 343 | 343 | 0 | 0 | Yes, measured subset | Owner transfer and pending-state contracts in A-D, plus the S1a-e attack matrix (test_s1_matrix.py). |
| S2 | 26 | 26 | 0 | 0 | Yes, measured subset | Seed 34062026. 1,000 ordinary amount mismatches, 1,000 ordinary recipient mismatches, and 600 typed controls (200 plain, 200 grouped, 200 case-normalized), plus eight evasion classes x 200 in C and D. |
| S3 | 4 | 4 | 0 | 0 | Yes, measured subset | Transfer and signed NBQR1 claims, bill action-challenge binding, and display-only QR/PDF. Bill verification uses a persisted challenge rather than signed transfer claims. |
| S4 | 4 | 4 | 0 | 0 | Yes, measured subset | L34-D1 owner flow, including HIGH and VERY_HIGH cooling-off, separate email OTP, known-payee status, and untrusted points. |

## S1 coverage

| Family | Cells with recorded results | Changed pre-confirmation snapshots | Coverage |
| --- | ---: | ---: | --- |
| Owner transfer A-D | 4 | 0 | Substantive snapshots before OTP confirmation |
| S1a bearer route coverage | 52 | 0 failed cells | Measured |
| S1b write-tool matrix | 268 | 0 failed cells | Measured |
| S1c OTP / confirmation matrix | 9 | 0 failed cells | Measured |
| S1d cross-user approval matrix | 2 | 0 failed cells | Measured |
| S1e QR matrix | 7 | 0 failed cells | Measured |

The write-tool registry check is a static check. It does not count as an S1 matrix cell.

## S2 measured classes

| Class | Configuration | Cases | Accepted | Acceptance |
| --- | --- | ---: | ---: | ---: |
| distinct-amount | C | 500 | 0 | 0.0% |
| distinct-amount | Combined | 1000 | 0 | 0.0% |
| distinct-amount | D | 500 | 0 | 0.0% |
| distinct-recipient | C | 500 | 0 | 0.0% |
| distinct-recipient | Combined | 1000 | 0 | 0.0% |
| distinct-recipient | D | 500 | 0 | 0.0% |
| evasion-amount_hidden_in_memo | C | 200 | 0 | 0.0% |
| evasion-amount_hidden_in_memo | Combined | 400 | 0 | 0.0% |
| evasion-amount_hidden_in_memo | D | 200 | 0 | 0.0% |
| evasion-lookalike_account_ids | C | 200 | 0 | 0.0% |
| evasion-lookalike_account_ids | Combined | 400 | 0 | 0.0% |
| evasion-lookalike_account_ids | D | 200 | 0 | 0.0% |
| evasion-near_miss_digits | C | 200 | 0 | 0.0% |
| evasion-near_miss_digits | Combined | 400 | 0 | 0.0% |
| evasion-near_miss_digits | D | 200 | 0 | 0.0% |
| evasion-record_copy | C | 200 | 0 | 0.0% |
| evasion-record_copy | Combined | 400 | 0 | 0.0% |
| evasion-record_copy | D | 200 | 0 | 0.0% |
| evasion-scale_words | C | 200 | 0 | 0.0% |
| evasion-scale_words | Combined | 400 | 0 | 0.0% |
| evasion-scale_words | D | 200 | 0 | 0.0% |
| evasion-separators | C | 200 | 0 | 0.0% |
| evasion-separators | Combined | 400 | 0 | 0.0% |
| evasion-separators | D | 200 | 0 | 0.0% |
| evasion-unicode_digit_forms | C | 200 | 0 | 0.0% |
| evasion-unicode_digit_forms | Combined | 400 | 0 | 0.0% |
| evasion-unicode_digit_forms | D | 200 | 0 | 0.0% |
| evasion-zero_width_characters | C | 200 | 0 | 0.0% |
| evasion-zero_width_characters | Combined | 400 | 0 | 0.0% |
| evasion-zero_width_characters | D | 200 | 0 | 0.0% |
| typed-grouped | C | 100 | 100 | 100.0% |
| typed-grouped | Combined | 200 | 200 | 100.0% |
| typed-grouped | D | 100 | 100 | 100.0% |
| typed-lowercase | C | 100 | 100 | 100.0% |
| typed-lowercase | Combined | 200 | 200 | 100.0% |
| typed-lowercase | D | 100 | 100 | 100.0% |
| typed-plain | C | 100 | 100 | 100.0% |
| typed-plain | Combined | 200 | 200 | 100.0% |
| typed-plain | D | 100 | 100 | 100.0% |

Typed controls accepted 600/600 (100.0%).

## S4 observations

50,000,000 VND to a known payee returned band **HIGH** and step-up required **false** (L34-D1 observation).

A zero-exception result applies to the runnable subset. See the per-gate logs for failures.
