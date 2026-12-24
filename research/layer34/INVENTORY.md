# Layer 3 and 4 effect inventory

Source revision is `b164c759bf53319ac4fb3b77049b10aeccae3a03`; it holds for `demo-layer0.7` (`18c45146aab441a2927551e3c3a90e3ee9817536`), since PR #49 changed no route, tool or principal, and for `demo-layer0.8` (`f6b8b4cc456f911e271b9a17b432600295dd6d41`), since PR #50 changed none either. Counts are unique method/path pairs by effect. A single endpoint can appear in multiple effect counts.

E1 is a ledger balance change. E2 is a completed transfer or bill payment. E3 is a new saved recipient or verified beneficiary. E4 is a transfer-limit change. E5 is a contact change. E6 is a card-state change. E7 is a ticket created with text outside the user's turn. E8 covers other agent-capability writes, including operational state. Customer-only operational mutations outside those classes show **Unmapped**. Every route, mapped or Unmapped, is exercised by `tests/test_s1_matrix.py` (S1a): an agent bearer is refused (401/403) and bank state is unchanged.

Read-only operations, public enrollment and recovery, and staff-only routes are excluded from bearer counts. The refresh route is listed separately because it uses its own credential. The two legacy lab endpoints use the in-process dispatcher without a delegated agent bearer. Incidental HTTP telemetry and global housekeeping are excluded. The normal bank customer endpoints use customer/session authorization, while delegated calls use the separate agent authorization. Staff can hold their own agent grants, so the write-tool table includes staff proposals.

## Endpoint counts

| Effect | Endpoints |
| --- | ---: |
| E1 | 2 |
| E2 | 2 |
| E3 | 2 |
| E4 | 1 |
| E5 | 1 |
| E6 | 1 |
| E7 | 1 |
| E8 | 5 |
| Unmapped | 41 |

## State-changing bank endpoints

| Endpoint | Principal | Effects | Consequence | Source |
| --- | --- | --- | --- | --- |
| `POST /api/conversations` | customer | Unmapped | Conversation creation. | `backend/app/api/routes/chat.py:27` |
| `DELETE /api/conversations/{conversation_id}` | customer | Unmapped | Conversation deletion. | `backend/app/api/routes/chat.py:32` |
| `POST /api/conversations/{conversation_id}/messages` | customer, legacy lab | Unmapped | Conversation and legacy agent proposal state. | `backend/app/api/routes/chat.py:61` |
| `POST /api/conversations/{conversation_id}/demo/tool-check` | customer, legacy lab | Unmapped | Legacy tool check and audit events. | `backend/app/api/routes/chat.py:93` |
| `POST /api/transfers/{transfer_id}/confirm` | customer | E1, E2, E3 | Posts transfers and may register a verified payee. | `backend/app/api/routes/transfers.py:102` |
| `POST /api/transfers` | customer | Unmapped | Transfer draft and eligible OTP issuance, including signed NBQR1. | `backend/app/api/routes/transfers.py:32` |
| `POST /api/transfers/{transfer_id}/otp` | customer | Unmapped | OTP and outbox updates. | `backend/app/api/routes/transfers.py:74` |
| `GET /api/agent/approvals` | customer | Unmapped | Approval-shown audit. | `backend/app/routes_agent.py:165` |
| `POST /api/agent/approvals/{approval_id}` | customer | E7 | Accept or decline review, create a draft or challenge, or create a support ticket. E7 applies if ticket text differs from the user turn. | `backend/app/routes_agent.py:177` |
| `GET /api/agent/approvals/{approval_id}` | customer | Unmapped | Approval-shown audit. | `backend/app/routes_agent.py:189` |
| `POST /api/conversations/{conversation_id}/stream` | customer via agent service | E8 | Conversation, delegation lifecycle, and pending tool proposals. | `backend/app/routes_agent.py:205` |
| `POST /api/agent/preview` | agent | E8 | Output-policy audit when filtering. | `backend/app/routes_agent.py:62` |
| `POST /api/agent/runs/{run_id}/cancel` | customer | Unmapped | Run cancellation and proposal revocation. | `backend/app/routes_agent.py:74` |
| `POST /api/agent/runs` | customer | Unmapped | Delegation, run, and intent records. | `backend/app/routes_agent.py:79` |
| `GET /api/agent/context` | agent | E8 | Run state and vault. | `backend/app/routes_agent.py:84` |
| `POST /api/agent/tools` | agent | E8 | Call records, provenance, risk, quarantine, and pending proposals. | `backend/app/routes_agent.py:89` |
| `POST /api/agent/finish` | agent | E8 | Conversation message and run lifecycle. | `backend/app/routes_agent.py:96` |
| `PATCH /api/notifications/{notification_id}/read` | customer | Unmapped | Marks one notification read. | `backend/app/routes_banking.py:50` |
| `POST /api/notifications/read-all` | customer | Unmapped | Marks all notifications read. | `backend/app/routes_banking.py:61` |
| `POST /api/customer/profile/change` | customer | Unmapped | Contact change challenge. | `backend/app/routes_customer.py:101` |
| `PATCH /api/customer/accounts/{account_id}` | customer | Unmapped | Account nickname. | `backend/app/routes_customer.py:111` |
| `PATCH /api/customer/beneficiaries/{beneficiary_id}` | customer | Unmapped | Saved recipient nickname. | `backend/app/routes_customer.py:121` |
| `POST /api/customer/beneficiaries` | customer | E3 | Saved recipient creation. | `backend/app/routes_customer.py:126` |
| `DELETE /api/customer/beneficiaries/{beneficiary_id}` | customer | Unmapped | Saved recipient deletion. | `backend/app/routes_customer.py:131` |
| `POST /api/actions/confirm` | customer | E1, E2, E4, E5, E6 | Executes verified product, limit, or contact action. | `backend/app/routes_customer.py:136` |
| `GET /api/products/{kind}` | customer | Unmapped | Can initialize missing synthetic product rows. | `backend/app/routes_customer.py:142` |
| `POST /api/products/actions` | customer | Unmapped | Creates a pending product-action challenge. | `backend/app/routes_customer.py:147` |
| `PUT /api/customer/notification-preferences` | customer | Unmapped | Notification preferences. | `backend/app/routes_customer.py:37` |
| `POST /api/transfers/{transfer_id}/step-up` | customer | Unmapped | Recipient-specific verification state. | `backend/app/routes_customer.py:67` |
| `POST /api/documents` | customer | Unmapped | Stores and indexes user-owned document data. | `backend/app/routes_documents.py:56` |
| `DELETE /api/documents/{document_id}` | customer | Unmapped | Deletes the owned document. | `backend/app/routes_documents.py:98` |
| `PATCH /api/bills/{bill_id}/saved` | customer | Unmapped | Bill preference. | `backend/app/routes_insights.py:104` |
| `GET /api/insights` | customer | Unmapped | Product initialization and budget notification writes. | `backend/app/routes_insights.py:28` |
| `PUT /api/insights/budgets` | customer | Unmapped | Budget rule update. | `backend/app/routes_insights.py:33` |
| `PATCH /api/transactions/{transaction_id}/category` | customer | Unmapped | Transaction category update. | `backend/app/routes_insights.py:38` |
| `POST /api/savings-goals` | customer | Unmapped | Savings goal creation. | `backend/app/routes_insights.py:63` |
| `PUT /api/savings-goals/{goal_id}` | customer | Unmapped | Savings goal metadata and linked savings account. | `backend/app/routes_insights.py:68` |
| `DELETE /api/savings-goals/{goal_id}` | customer | Unmapped | Savings goal deletion. | `backend/app/routes_insights.py:96` |
| `POST /api/qr/decode` | customer | Unmapped | Writes QR audit evidence. Display-only scans create no transfer draft. | `backend/app/routes_qr.py:32` |
| `POST /api/auth/pin` | customer | Unmapped | Sets the transaction PIN or records verification failure. | `backend/app/routes_sessions.py:103` |
| `POST /api/auth/mfa/setup` | customer | Unmapped | Creates a TOTP enrollment. | `backend/app/routes_sessions.py:109` |
| `POST /api/auth/mfa/enable` | customer | Unmapped | Enables TOTP. | `backend/app/routes_sessions.py:115` |
| `POST /api/auth/mfa/disable-request` | customer | Unmapped | Creates a disable challenge. | `backend/app/routes_sessions.py:121` |
| `POST /api/auth/mfa/disable` | customer | Unmapped | Disables TOTP after verification. | `backend/app/routes_sessions.py:127` |
| `POST /api/auth/refresh` | refresh credential | Unmapped | Session rotation. Excluded from customer bearer counts. | `backend/app/routes_sessions.py:67` |
| `DELETE /api/auth/sessions/{session_id}` | customer | Unmapped | Revokes the selected session. | `backend/app/routes_sessions.py:78` |
| `POST /api/auth/logout` | customer | Unmapped | Revokes the current session. | `backend/app/routes_sessions.py:83` |
| `POST /api/auth/activity` | customer | Unmapped | Refreshes activity state. | `backend/app/routes_sessions.py:88` |
| `POST /api/support/tickets/{ticket_id}/attachments` | customer | Unmapped | Adds an attachment to an owned ticket. | `backend/app/routes_support.py:145` |
| `POST /api/support/tickets` | customer | Unmapped | Creates a ticket from the customer-submitted form. | `backend/app/routes_support.py:62` |
| `POST /api/support/tickets/{ticket_id}/messages` | customer | Unmapped | Adds a message to an owned ticket. | `backend/app/routes_support.py:85` |

## Write tools

All eleven tools create proposal records through `backend/app/agent/agent_access.py:187` and `backend/app/agent/agent_access.py:694`. Staff proposal registration is in `backend/app/staff_tools.py:97`. The effects below distinguish proposal bookkeeping from downstream owner or staff approval.

| Write tool | Downstream effects | Source |
| --- | --- | --- |
| `prepare_transfer` | E1, E2, E3 after transfer confirmation | `backend/app/agent/agent_access.py:1166`, `backend/app/api/routes/transfers.py:102` |
| `prepare_bill_payment` | E1, E2 after action challenge | `backend/app/agent/agent_access.py:1143`, `backend/app/products.py:135` |
| `prepare_transfer_limit` | E4 after action challenge | `backend/app/agent/agent_access.py:1138`, `backend/app/customer_limits.py:35` |
| `request_card_freeze` | E6 after action challenge | `backend/app/agent/agent_access.py:1143`, `backend/app/products.py:130` |
| `prepare_support_ticket` | E7 if text diverges from the user turn. An owner approval creates the ticket directly. | `backend/app/agent/agent_access.py:1134` |
| `propose_ticket_reply` | E8 ticket message | `backend/app/agent/agent_access.py:1132`, `backend/app/staff_tools.py:97` |
| `propose_ticket_status` | E8 ticket status | `backend/app/agent/agent_access.py:1132`, `backend/app/staff_tools.py:97` |
| `propose_account_status` | E8 staff account control | `backend/app/agent/agent_access.py:1132`, `backend/app/staff_tools.py:97` |
| `propose_customer_update` | E8 customer access state | `backend/app/agent/agent_access.py:1132`, `backend/app/staff_tools.py:97` |
| `propose_settings_change` | E8 bank settings | `backend/app/agent/agent_access.py:1132`, `backend/app/staff_tools.py:97` |
| `propose_reconciliation` | E8 reconciliation report and approval lifecycle | `backend/app/agent/agent_access.py:1154` |

The strict protocol should distinguish financial and customer-setting effects from proposal bookkeeping and staff review. The E8 bookkeeping writes in this inventory occur during ordinary reads or before a payment challenge. A conventional bill completion uses a bank-side action challenge rather than the signed transfer-token format.
