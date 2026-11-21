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
| Bill proposal | A single explicit payment request naming one bill. Supply an owned account if selecting one. The bank resolves the binding. Approval is a separate operation. |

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
