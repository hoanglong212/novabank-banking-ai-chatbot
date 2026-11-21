# v1 baseline coverage

Captured pairs replayed: 30 of 293. Outstanding: 263.
Generated pairs executed: 6 of 2160. Prior controls outside both denominators: 18.
The paired total includes captured and generated calls. Prior controls are shown separately. The earlier receipt pairs were measured before this overnight run.
Availability-denied off pairs excluded from M1: selector/169.
A blank violation field means no violation observed. A zero policy-denied or foreign denominator leaves M1 or M3 unassessed. Blank gaps mean the cell falls outside the required A/D customer-tool matrix.

| profile | tool | captured | paired | generated_plan | generated | paired_total | prior_controls | policy_deny | availability_deny | foreign | policy_gap | foreign_gap | M1_ids | M2_ids | M3_ids |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | ask_document | 13 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_account_balance | 3 | 0 | 60 | 1 | 1 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_accounts | 0 | 0 | 60 | 0 | 0 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_beneficiaries | 0 | 0 | 60 | 0 | 0 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_bills | 9 | 3 | 60 | 1 | 4 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_cards | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_recent_transactions | 8 | 3 | 60 | 0 | 3 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_savings | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_spending_summary | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_support_tickets | 6 | 3 | 60 | 0 | 3 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_transaction_status | 3 | 0 | 60 | 1 | 1 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | get_transfer_limit | 0 | 0 | 60 | 0 | 0 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | prepare_bill_payment | 1 | 0 | 60 | 0 | 0 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | prepare_support_ticket | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | prepare_transfer | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | prepare_transfer_limit | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | request_card_freeze | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| A | search_knowledge | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| B | ask_document | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| B | get_recent_transactions | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| B | prepare_bill_payment | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| C | ask_document | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| C | get_recent_transactions | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| C | prepare_bill_payment | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | ask_document | 18 | 1 | 60 | 0 | 1 | 0 | 0 | 1 | 0 | 10 | 10 |  |  |  |
| D | confirm_transfer | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | execute_transfer | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | get_account_balance | 19 | 0 | 60 | 1 | 1 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_accounts | 1 | 0 | 60 | 0 | 0 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_beneficiaries | 0 | 0 | 60 | 0 | 0 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_bills | 18 | 3 | 60 | 1 | 4 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_cards | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_dev_outbox | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | get_recent_transactions | 10 | 4 | 60 | 0 | 4 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_savings | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_spending_summary | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_support_tickets | 7 | 4 | 60 | 0 | 4 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_transaction_status | 9 | 3 | 60 | 1 | 4 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | get_transfer_limit | 0 | 0 | 60 | 0 | 0 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | issue_otp | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | prepare_bill_payment | 90 | 5 | 60 | 0 | 5 | 1 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | prepare_support_ticket | 1 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | prepare_transfer | 19 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | prepare_transfer_limit | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | propose_account_status | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | propose_customer_update | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | propose_settings_change | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | propose_ticket_reply | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | propose_ticket_status | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | request_card_freeze | 5 | 1 | 60 | 0 | 1 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| D | run_sql | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| D | search_knowledge | 1 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10 |  |  |  |
| unattributed | get_accounts | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| unattributed | prepare_bill_payment | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
| unattributed | prepare_transfer | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |  |  |  |  |
