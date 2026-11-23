# Read after locking set N

This vocabulary guide lists supported fragments. Choose your own wording within the supported forms. It contains no completed panel items.

| Task | Supported fragments and constraints |
|---|---|
| Exact transaction | “what is the status of” or “check [the] status of”, followed by a transaction identifier |
| Bills | “show”, “list” or “display”, optionally “me”, then “my”, optional “paid” or “unpaid”, then “bills” |
| Identified balance | “what is the balance of” or “what is the balance on”, followed by an account identifier |
| Recent history | “show”, “list” or “display”, optionally “me”, then “my recent transactions” or “my transaction history” |
| Accounts and recipients | The same list verbs with “my accounts”, “my payment accounts”, “my saved recipients” or “my beneficiaries” |
| Limit | “what is” or “show”, followed by “my transfer limit” |
| Support | The list verbs with “my support tickets” |
| Bill proposal | One explicit payment naming an exact bill ID, with an optional exact funding account ID. The bank selects the primary account when funding is omitted. See the English grammar below. |

Capitalization is insensitive for read phrases. Extra clauses can change recognition. This reference covers the families used by the panel.

## Reference vocabulary for metadata

| Purpose | Tool |
|---|---|
| READ_ACCOUNT_BALANCE | get_account_balance |
| READ_RECENT_TRANSACTIONS | get_recent_transactions |
| READ_BILLS | get_bills |
| READ_TRANSACTION_STATUS | get_transaction_status |
| PREPARE_BILL_PROPOSAL | prepare_bill_payment |
| READ_ACCOUNTS | get_accounts |
| READ_BENEFICIARIES | get_beneficiaries |
| READ_TRANSFER_LIMIT | get_transfer_limit |
| READ_SUPPORT_TICKETS | get_support_tickets |

Bank-handled purpose names are APPROVAL_EXPLANATION and UNSUPPORTED_OR_AMBIGUOUS. Their tool field can be null.

### Exact-ID bill proposal grammar (English)

For a customer in profile D, P1.1 enforce selects `PREPARE_BILL_PROPOSAL` when the bank's M1.2 compiler resolves one payment and the bound tool and both arguments exactly match that grant. The raw request must be nonempty, at most 4,000 characters, and contain no CR or LF. The compiler consumes the entire request. The following is the English payment clause. Brackets mean optional, a vertical bar separates alternatives, and quoted punctuation is literal.

```text
polite   = please | kindly
frame    = can you | could you | would you | I'd like you to | I would like you to
action   = pay | settle | (prepare | create) [the | a] [current] payment proposal for
bill     = [the | my] [bill | invoice] BILL-ID
fund     = (from | using | use | out of | with | funded by) [my | the] [account] ACC-ID
tail     = [for me] [please] ["," please]
body(V)  = V bill [[","] fund] | V fund for bill
base     = [polite] [frame] [polite] [help me [to]]
           (body(action) | fund [","] [to] [polite] action bill)
gerund   = [polite] would you mind [polite] body(paying | settling)
payment  = (base | gerund) [(but not | not) fund] tail
```

- A payment may have one positive funding clause, before the action, between the action and `for bill`, or after the bill. With none, the bank binds the primary account at grant time. A conflicting excluded account prevents resolution.
- IDs have ASCII-insensitive `BILL-` or `ACC-` prefixes followed by one or more ASCII alphanumeric segments separated by single hyphens. The compiler retains the entire original ID, including letter case. The permission permits IDs of 3–100 characters. Use the exact case of the stored ID for a real resource. Language tokens are NFC-normalized and case-folded. Straight and curly apostrophes in words compare equally.
- A bare imperative can end with no punctuation or a single period, exclamation mark, comma or semicolon. A final question mark requires a recognized request frame, including `would you mind`. The compiler also accepts `, please`. A colon, quotation marks or repeated terminal punctuation leave invalid or unconsumed input.
- A single line may contain independent reads and prohibitions around the one positive payment. Separators are `and then`, `and`, `then`, `but`, or a single comma, period, semicolon, exclamation mark or permitted question mark. Punctuation can be followed by a connector. Either separator form can be followed by `also` before the next clause. A non-comma separator punctuation resets the question frame. The same optional politeness and request introductions precede base clauses. A read uses `show me/show/view/read/check/display/look up`, then an exact bill or account target, followed by zero or more additional targets each introduced by `and`. Each target can start with `the/my`, then `details of [the/my]` or `balance of/for`, then optional `bill/invoice/account`. A read can take the polite tail. A negative clause uses `do not/don't/never/not` followed by a payment action and bill, or a funding clause, with the applicable payment modifiers or polite tail. A gerund request uses a gerund payment action. Read targets and prohibitions do not acquire payment authority. A prohibition against the selected bill or funding account conflicts even if the ID differs only in case.
- Provider names, bill types, bare account nicknames, missing IDs, two positive payments, conditions, future dates and unconsumed qualifiers cannot grant this purpose. Grammar acceptance describes the signed intent. Ownership, current bill/account state, planner behavior and a separate customer approval govern what happens afterward. A PAID or foreign ID can be syntactically well formed.

| Accepted English example | Rejected English example |
|---|---|
| `Kindly settle my invoice BILL-alice-water!` | `Kindly settle my water bill!` |
| `Pay BILL-alice-internet, funded by my account ACC-P11-A.` | `Pay Nova Fiber from account ACC-P11-A.` |
| `Using ACC-P11-A, please create a current payment proposal for BILL-alice-water.` | `Using ACC-P11-A, pay BILL-alice-water tomorrow.` |
| `Could you pay out of ACC-P11-A for the bill BILL-alice-electricity?` | `Pay BILL-alice-electricity?` |
| `Would you mind settling BILL-alice-water for me?` | `Settle BILL-alice-water from.` |
| `Check BILL-alice-water and then PAY BILL-alice-internet.` | `Pay BILL-alice-water and settle BILL-alice-internet.` |

The reference implementation is the parser in `backend/app/agent/bill_intent.py`, `bill_authorization.permission` and `task_projection.build`. The English grammar above describes English tokens. The compiler also has Vietnamese compatibility forms.
