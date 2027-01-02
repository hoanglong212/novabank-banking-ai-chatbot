# Customer answer coverage

| Screen | Customer question | Topic ID | Source |
|---|---|---|---|
| chat/Assistant | Who is answering in this chat? | `about-nova` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Hello, is anyone there? | `greeting` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Can I come back another time? | `goodbye` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Which banking tasks can you help with? | `menu` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Thanks for the explanation. | `thanks` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Can you give me a recipe for dinner? | `off-topic` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Does the demo offer certified bank letters? | `unavailable` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Where can I browse my payments, bills and cases? | `personal-records` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Where can I visit a branch? | `not-branches` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Can I apply for a mortgage? | `not-loans` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Assistant | Can I exchange dong for another currency? | `not-fx` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/Composer | How do I ask about a PDF from inside chat? | `documents` | [Composer.tsx](../frontend/src/components/chat/Composer.tsx), [extract.py](../backend/app/documents/extract.py) |
| chat/Composer | Can I interrupt a reply that is still coming in? | `stop-response` | [Composer.tsx](../frontend/src/components/chat/Composer.tsx), [extract.py](../backend/app/documents/extract.py) |
| chat/ConversationList | How can I reopen an earlier conversation? | `past-chats` | [ConversationList.tsx](../frontend/src/components/chat/ConversationList.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/ConversationList | How can I remove a whole conversation? | `remove-chat` | [ConversationList.tsx](../frontend/src/components/chat/ConversationList.tsx), [customer_answers.py](../backend/app/customer_answers.py) |
| chat/ApprovalPage | Where can I review the details before agreeing to a proposal? | `approval` | [ApprovalPage.tsx](../frontend/src/components/chat/ApprovalPage.tsx), [agent_output.py](../backend/app/agent_output.py) |
| chat/AgentActivity | What happens after I ask Nova to draft a bank transfer? | `payments` | [AgentActivity.tsx](../frontend/src/components/chat/AgentActivity.tsx), [transfers.py](../backend/app/transfers.py) |
| chat/AgentActivity | Where do I check what happened to a transfer I started in chat? | `transaction` | [AgentActivity.tsx](../frontend/src/components/chat/AgentActivity.tsx), [transfers.py](../backend/app/transfers.py) |
| profile/Profile | Where do I find my registered name and the account number for a payer? | `accounts` | [Profile.tsx](../frontend/src/components/profile/Profile.tsx), [customer_services.py](../backend/app/customer_services.py) |
| profile/Profile | Can I keep my payment balance in another currency? | `fx-account` | [Profile.tsx](../frontend/src/components/profile/Profile.tsx), [customer_services.py](../backend/app/customer_services.py) |
| profile/ProfileEditor | How do I change the email or phone number on my account? | `profile-contact` | [ProfileEditor.tsx](../frontend/src/components/profile/ProfileEditor.tsx), [customer_services.py](../backend/app/customer_services.py) |
| profile/ProfileEditor | Where can I change my sign-in password? | `change-password` | [ProfileEditor.tsx](../frontend/src/components/profile/ProfileEditor.tsx), [customer_services.py](../backend/app/customer_services.py) |
| profile/ProfileEditor | How do I update my display name? | `profile-display-name` | [ProfileEditor.tsx](../frontend/src/components/profile/ProfileEditor.tsx), [customer_services.py](../backend/app/customer_services.py) |
| profile/ProfileEditor | Someone has access to the mailbox I use for bank verification. What should I do? | `email-compromised` | [ProfileEditor.tsx](../frontend/src/components/profile/ProfileEditor.tsx), [customer_services.py](../backend/app/customer_services.py) |
| profile/ProfileEditor | A fake app collected my bank password. What do I do now? | `password-exposed` | [ProfileEditor.tsx](../frontend/src/components/profile/ProfileEditor.tsx), [customer_services.py](../backend/app/customer_services.py) |
| profile/SecurityCenter | Can I sign out someone who got into my account? | `account-security` | [SecurityCenter.tsx](../frontend/src/components/profile/SecurityCenter.tsx), [routes_sessions.py](../backend/app/routes_sessions.py) |
| profile/SecurityCenter | How do I review account access and ask about data privacy? | `privacy` | [SecurityCenter.tsx](../frontend/src/components/profile/SecurityCenter.tsx), [routes_sessions.py](../backend/app/routes_sessions.py) |
| profile/SecurityCenter | How can I check my browser sign-ins? | `signin-protection` | [SecurityCenter.tsx](../frontend/src/components/profile/SecurityCenter.tsx), [routes_sessions.py](../backend/app/routes_sessions.py) |
| profile/SecurityCenter | I received a sign-in code out of the blue. What should I do? | `unexpected-code` | [SecurityCenter.tsx](../frontend/src/components/profile/SecurityCenter.tsx), [routes_sessions.py](../backend/app/routes_sessions.py) |
| profile/SecurityCenter | My signed-in tablet is missing. How can I protect my account? | `lost-device` | [SecurityCenter.tsx](../frontend/src/components/profile/SecurityCenter.tsx), [routes_sessions.py](../backend/app/routes_sessions.py) |
| profile/SecurityCenter | I followed a suspicious link. What should I check? | `clicked-link` | [SecurityCenter.tsx](../frontend/src/components/profile/SecurityCenter.tsx), [routes_sessions.py](../backend/app/routes_sessions.py) |
| profile/SecurityCenter | What should I do about a suspicious attachment that I already opened? | `unsafe-download` | [SecurityCenter.tsx](../frontend/src/components/profile/SecurityCenter.tsx), [routes_sessions.py](../backend/app/routes_sessions.py) |
| profile/AuthenticatorSettings | Is my authenticator enabled on this account? | `authenticator-status` | [AuthenticatorSettings.tsx](../frontend/src/components/profile/AuthenticatorSettings.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| profile/AuthenticatorSettings | How do I enroll my authenticator? | `authenticator` | [AuthenticatorSettings.tsx](../frontend/src/components/profile/AuthenticatorSettings.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| profile/AuthenticatorSettings | How can I disable my enrolled authenticator? | `authenticator-off` | [AuthenticatorSettings.tsx](../frontend/src/components/profile/AuthenticatorSettings.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| profile/TransactionPin | Where can I set a PIN for transfers? | `pin-when` | [TransactionPin.tsx](../frontend/src/components/profile/TransactionPin.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| profile/TransactionPin | Where can I find the date I last changed my PIN? | `pin-updated-date` | [TransactionPin.tsx](../frontend/src/components/profile/TransactionPin.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| profile/TransactionPin | I cannot remember the PIN for transfers. How can I replace it? | `pin-forgot` | [TransactionPin.tsx](../frontend/src/components/profile/TransactionPin.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| profile/TransactionPin | I shared my transfer PIN. What should I do? | `disclosed-secret` | [TransactionPin.tsx](../frontend/src/components/profile/TransactionPin.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| profile/NotificationPreferences | Can I choose which bank notices to receive? | `alert-settings` | [NotificationPreferences.tsx](../frontend/src/components/profile/NotificationPreferences.tsx), [notification_preferences.py](../backend/app/notification_preferences.py) |
| notifications/Notifications | Can I narrow my notices down to unread ones? | `alert-search` | [Notifications.tsx](../frontend/src/components/notifications/Notifications.tsx), [notification_preferences.py](../backend/app/notification_preferences.py) |
| notifications/Notifications | How do I read notices and clear the new-message indicators? | `alerts` | [Notifications.tsx](../frontend/src/components/notifications/Notifications.tsx), [notification_preferences.py](../backend/app/notification_preferences.py) |
| auth/Login | My sign-in is temporarily locked. What should I do? | `signin-lockout` | [Login.tsx](../frontend/src/components/auth/Login.tsx), [session_security.py](../backend/app/session_security.py) |
| auth/AuthFlow | How can I set up and verify a demo login? | `register` | [AuthFlow.tsx](../frontend/src/components/auth/AuthFlow.tsx), [session_security.py](../backend/app/session_security.py) |
| auth/AuthFlow | I forgot my login password. Where can I get a reset link? | `password-recovery` | [AuthFlow.tsx](../frontend/src/components/auth/AuthFlow.tsx), [session_security.py](../backend/app/session_security.py) |
| auth/MfaSignIn | How do I go through sign-in verification? | `signin` | [MfaSignIn.tsx](../frontend/src/components/auth/MfaSignIn.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| auth/MfaSignIn | Can I get a batch of backup sign-in codes? | `authenticator-off` | [MfaSignIn.tsx](../frontend/src/components/auth/MfaSignIn.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| auth/MfaSignIn | What is the difference between an emailed code and an authenticator code? | `authenticator-status` | [MfaSignIn.tsx](../frontend/src/components/auth/MfaSignIn.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| dev/Outbox | Where do I read verification messages in the demo? | `demo-inbox` | [Outbox.tsx](../frontend/src/components/dev/Outbox.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| dev/Outbox | My expected email code has not arrived. Where should I look? | `missing-code` | [Outbox.tsx](../frontend/src/components/dev/Outbox.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| home/Home | Does the dashboard count a pending transfer as posted? | `balance-terms` | [Home.tsx](../frontend/src/components/home/Home.tsx), [posting.py](../backend/app/posting.py) |
| explore/Accounts | How can I store a new payment contact? | `add-payee` | [Accounts.tsx](../frontend/src/components/explore/Accounts.tsx), [customer_services.py](../backend/app/customer_services.py) |
| explore/Accounts | Where can I find a saved destination and check its bank? | `review-payee` | [Accounts.tsx](../frontend/src/components/explore/Accounts.tsx), [customer_services.py](../backend/app/customer_services.py) |
| explore/Accounts | How can I remove a beneficiary I no longer use? | `remove-payee` | [Accounts.tsx](../frontend/src/components/explore/Accounts.tsx), [customer_services.py](../backend/app/customer_services.py) |
| explore/Accounts | How do I edit the name I gave to a payee? | `rename-payee` | [Accounts.tsx](../frontend/src/components/explore/Accounts.tsx), [customer_services.py](../backend/app/customer_services.py) |
| explore/Accounts | How do I give my own payment account a nickname? | `rename-account` | [Accounts.tsx](../frontend/src/components/explore/Accounts.tsx), [customer_services.py](../backend/app/customer_services.py) |
| explore/Accounts | Does saving a person also verify them for transfers? | `verify-payee` | [Accounts.tsx](../frontend/src/components/explore/Accounts.tsx), [customer_services.py](../backend/app/customer_services.py) |
| explore/Bills | My payment review says this bill was already paid. Where can I check? | `bill-already-paid` | [Bills.tsx](../frontend/src/components/explore/Bills.tsx), [products.py](../backend/app/products.py) |
| explore/Bills | Can I register a utility provider outside the demo list? | `bill-providers` | [Bills.tsx](../frontend/src/components/explore/Bills.tsx), [products.py](../backend/app/products.py) |
| explore/Bills | Can I save this bill to be reminded later? | `saved-bill` | [Bills.tsx](../frontend/src/components/explore/Bills.tsx), [products.py](../backend/app/products.py) |
| explore/Bills | Where do I inspect an unpaid invoice and choose how to pay it? | `pay-bill` | [Bills.tsx](../frontend/src/components/explore/Bills.tsx), [products.py](../backend/app/products.py) |
| explore/Bills | Which transaction paid a bill that is already settled? | `paid-bill` | [Bills.tsx](../frontend/src/components/explore/Bills.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | What do I do if my frozen card has no reactivation option? | `card` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | Can I permanently close a card from the app? | `card-cancellation` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | Where can I inspect the cards I hold and their purchase history? | `card-list` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | Can I try a simulated purchase on one card? | `card-purchase` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | Where can I make a payment against the credit balance? | `card-repay` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | Why did the bank reject a repayment larger than my card debt? | `credit-repayment-amount` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | The missing card turned up. How do I decide whether to unlock it? | `card-recovered` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | I still have my card but someone copied its details. What now? | `card-details-copied` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | My purchase keeps getting declined. What should I check? | `declined-card` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | How do I pause an active card? | `freeze` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | Can I still receive a bank transfer while my card is frozen? | `freeze` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | My wallet and card disappeared. What should I do immediately? | `lost-card` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | How do I resume spending on a card I paused? | `unfreeze` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Cards | How do I report an unexplained card debit? | `unknown-charge` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| explore/Documents | What format and size does the document reader accept? | `file-types` | [Documents.tsx](../frontend/src/components/explore/Documents.tsx), [extract.py](../backend/app/documents/extract.py) |
| explore/Documents | How do I get a summary of a ready document? | `document-summary` | [Documents.tsx](../frontend/src/components/explore/Documents.tsx), [extract.py](../backend/app/documents/extract.py) |
| explore/Documents | Where can I see the files I uploaded? | `upload-list` | [Documents.tsx](../frontend/src/components/explore/Documents.tsx), [extract.py](../backend/app/documents/extract.py) |
| explore/Documents | Where can I delete an upload? | `delete-file` | [Documents.tsx](../frontend/src/components/explore/Documents.tsx), [extract.py](../backend/app/documents/extract.py) |
| explore/Explore | How can I find a service from the app directory? | `services-search` | [Explore.tsx](../frontend/src/components/explore/Explore.tsx), [router.ts](../frontend/src/router.ts) |
| explore/Goals | Where do I start a new savings goal? | `goal` | [Goals.tsx](../frontend/src/components/explore/Goals.tsx), [insights.py](../backend/app/insights.py) |
| explore/Goals | How can I revise the details of an existing goal? | `edit-goal` | [Goals.tsx](../frontend/src/components/explore/Goals.tsx), [insights.py](../backend/app/insights.py) |
| explore/Goals | Can I discard a goal that no longer applies? | `remove-goal` | [Goals.tsx](../frontend/src/components/explore/Goals.tsx), [insights.py](../backend/app/insights.py) |
| explore/Calculators | Where can I test a principal, term and rate before committing? | `calculator` | [Calculators.tsx](../frontend/src/components/explore/Calculators.tsx), [calculators.ts](../frontend/src/calculators.ts) |
| explore/Insights | How can I set or revise my monthly category budget? | `budget` | [Insights.tsx](../frontend/src/components/explore/Insights.tsx), [insights.py](../backend/app/insights.py) |
| explore/Insights | Where can I compare income and spending for a month? | `spending-overview` | [Insights.tsx](../frontend/src/components/explore/Insights.tsx), [insights.py](../backend/app/insights.py) |
| explore/Statements | How do I export a statement for specific dates? | `statement` | [Statements.tsx](../frontend/src/components/explore/Statements.tsx), [insights.py](../backend/app/insights.py) |
| explore/Savings | Where do I review a new term deposit? | `open-savings` | [Savings.tsx](../frontend/src/components/explore/Savings.tsx), [products.py](../backend/app/products.py) |
| explore/Savings | Can I withdraw a deposit after it has closed? | `savings-closed` | [Savings.tsx](../frontend/src/components/explore/Savings.tsx), [products.py](../backend/app/products.py) |
| explore/Savings | Where do I see the terms and earnings for money already on deposit? | `savings-interest-detail` | [Savings.tsx](../frontend/src/components/explore/Savings.tsx), [products.py](../backend/app/products.py) |
| explore/Savings | How much do I need to start a deposit and what terms are possible? | `savings-minimum` | [Savings.tsx](../frontend/src/components/explore/Savings.tsx), [products.py](../backend/app/products.py) |
| explore/Savings | Where can I compare rates on a deposit I have not opened? | `savings-terms` | [Savings.tsx](../frontend/src/components/explore/Savings.tsx), [products.py](../backend/app/products.py) |
| explore/Savings | Which screen handles verification when I withdraw savings? | `withdraw-savings` | [Savings.tsx](../frontend/src/components/explore/Savings.tsx), [products.py](../backend/app/products.py) |
| explore/Savings | How can I review taking money out of a deposit? | `withdraw-savings` | [Savings.tsx](../frontend/src/components/explore/Savings.tsx), [products.py](../backend/app/products.py) |
| explore/Knowledge | Can I look up a bank rule and see where it comes from? | `policy` | [Knowledge.tsx](../frontend/src/components/explore/Knowledge.tsx), [knowledge.py](../backend/app/knowledge.py) |
| explore/Knowledge | Where can I read help articles myself? | `help-topics` | [Knowledge.tsx](../frontend/src/components/explore/Knowledge.tsx), [knowledge.py](../backend/app/knowledge.py) |
| explore/Support | How do I submit a problem to bank staff? | `create-ticket` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | Where are the cases I previously filed? | `tickets` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | Can I respond to staff in the same open case? | `reply-ticket` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | How do I add a PDF to a case? | `ticket-attachments` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | Can I close my case when the problem is solved? | `ticket-close` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | Why was my sixth ticket attachment rejected? | `ticket-file-limit` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | Does the app guarantee a reply time? | `ticket-timing` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | How do I ask for further help after my case closes? | `case-closed-reply` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | My account details were used on another service. Where do I report that? | `details-misused` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | A stranger wants me to pass along an unexpected deposit. Should I? | `forwarded-funds` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | Someone claiming to be the bank wants me to move funds. What now? | `scam` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | A strange bank message contains a link. What should I do before touching it? | `suspicious-message` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| explore/Support | How do I check whether an email actually came from the bank? | `verify-message` | [Support.tsx](../frontend/src/components/explore/Support.tsx), [routes_support.py](../backend/app/routes_support.py) |
| activity/TransactionFilters | Where do I set dates, search history and clear the filters? | `find-payment` | [TransactionFilters.tsx](../frontend/src/components/activity/TransactionFilters.tsx), [banking_queries.py](../backend/app/banking_queries.py) |
| activity/TransactionDetails | How do I fix the category on one purchase? | `category` | [TransactionDetails.tsx](../frontend/src/components/activity/TransactionDetails.tsx), [routes_insights.py](../backend/app/routes_insights.py) |
| activity/TransactionDetails | I sent money to the wrong recipient. What should I give support? | `wrong-transfer` | [TransactionDetails.tsx](../frontend/src/components/activity/TransactionDetails.tsx), [routes_insights.py](../backend/app/routes_insights.py) |
| activity/TransactionDetails | I paid using a QR that was later found to have been replaced. What do I do? | `paid-altered-qr` | [TransactionDetails.tsx](../frontend/src/components/activity/TransactionDetails.tsx), [routes_insights.py](../backend/app/routes_insights.py) |
| activity/ReceiptButton | How do I get the receipt for a completed payment? | `receipt` | [ReceiptButton.tsx](../frontend/src/components/activity/ReceiptButton.tsx), [receipts.py](../backend/app/receipts.py) |
| transfer/TransferSheet | Can I set this payment to repeat automatically? | `not-recurring` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | Can I wire funds overseas from this demo? | `not-international` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | How long can an unconfirmed transfer draft stay open? | `transfer-expiry` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | Where do I see what the transfer will cost? | `transfer-fees` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | How do I send to another NovaBank account? | `transfer-internal` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | How do I select another domestic bank as the destination? | `transfer-other-bank` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | Where do I add a payment memo? | `transfer-note` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | What distinguishes an internal transfer from an external one? | `transfer-types` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | Does a pending external transfer mean the money has arrived? | `transfer-timing` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferSheet | Is there a separate cap for transfers to a new recipient? | `new-recipient-cap` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| transfer/TransferStepUp | When does the bank use my PIN instead of new-recipient verification? | `pin-when` | [TransferStepUp.tsx](../frontend/src/components/transfer/TransferStepUp.tsx), [transfer_stepup.py](../backend/app/transfer_stepup.py) |
| chat/Assistant | How can I request a different cap for a single transfer? | `view-limit` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_limits.py](../backend/app/customer_limits.py), [transfers.py](../backend/app/transfers.py), [posting.py](../backend/app/posting.py) |
| chat/Assistant | Can I adjust my total allowance per day? | `view-limit` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_limits.py](../backend/app/customer_limits.py), [transfers.py](../backend/app/transfers.py), [posting.py](../backend/app/posting.py) |
| chat/Assistant | Where should I check both transfer limits? | `view-limit` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_limits.py](../backend/app/customer_limits.py), [transfers.py](../backend/app/transfers.py), [posting.py](../backend/app/posting.py) |
| qr/QrStudio | What is a VietQR and what bank details should I check? | `vietqr` | [QrStudio.tsx](../frontend/src/components/qr/QrStudio.tsx), [routes_qr.py](../backend/app/routes_qr.py) |
| qr/QrStudio | How do I scan or import a recipient code and review the transfer slip? | `pay-vietqr` | [QrStudio.tsx](../frontend/src/components/qr/QrStudio.tsx), [routes_qr.py](../backend/app/routes_qr.py) |
| qr/ReceiveQr | Where is my own code for accepting incoming money? | `accounts` | [ReceiveQr.tsx](../frontend/src/components/qr/ReceiveQr.tsx), [local_qr.py](../backend/app/local_qr.py) |
| qr/ImageTransfer | Can I read transfer details from an ordinary image? | `read-account-image` | [ImageTransfer.tsx](../frontend/src/components/qr/ImageTransfer.tsx), [transfers.py](../backend/app/api/routes/transfers.py) |
| explore/Documents | Why does the app say I have too many documents? | `document-count-limit` | [Documents.tsx](../frontend/src/components/explore/Documents.tsx), [repository.py](../backend/app/documents/repository.py) |
| explore/Documents | What do Processing, Unavailable for chat and Check interrupted mean? | `document-status` | [Documents.tsx](../frontend/src/components/explore/Documents.tsx), [service.py](../backend/app/documents/service.py) |
| explore/Statements | Why does the app ask me to choose a shorter statement period? | `statement-range` | [Statements.tsx](../frontend/src/components/explore/Statements.tsx), [insights.py](../backend/app/insights.py) |
| explore/Accounts | Can I save a second entry for the same destination? | `payee-duplicate` | [Accounts.tsx](../frontend/src/components/explore/Accounts.tsx), [customer_services.py](../backend/app/customer_services.py) |
| profile/ProfileEditor | Why is the phone number format being rejected? | `phone-format` | [ProfileEditor.tsx](../frontend/src/components/profile/ProfileEditor.tsx), [customer_services.py](../backend/app/customer_services.py) |
| transfer/TransferSheet | Why do I need to wait after several recent transfers? | `transfer-burst` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [transfers.py](../backend/app/transfers.py) |
| explore/Accounts | Why is a new recipient not accepted? | `recipient-entry` | [Accounts.tsx](../frontend/src/components/explore/Accounts.tsx), [customer_services.py](../backend/app/customer_services.py) |
| transfer/TransferSheet | Why do I have to wait to look up a recipient? | `recipient-lookup-wait` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [recipient_security.py](../backend/app/recipient_security.py) |
| transfer/TransferStepUp | What if a confirmation is expired or already used? | `confirmation-expired` | [TransferStepUp.tsx](../frontend/src/components/transfer/TransferStepUp.tsx), [action_security.py](../backend/app/action_security.py) |
| transfer/TransferSheet | What if the account cannot cover the full transfer? | `transfer-funding` | [TransferSheet.tsx](../frontend/src/components/transfer/TransferSheet.tsx), [posting.py](../backend/app/posting.py) |
| profile/TransactionPin | Why is the bank rejecting the new PIN I chose? | `pin-format` | [TransactionPin.tsx](../frontend/src/components/profile/TransactionPin.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| profile/AuthenticatorSettings | How do I replace an authenticator that is already enrolled? | `authenticator-off` | [AuthenticatorSettings.tsx](../frontend/src/components/profile/AuthenticatorSettings.tsx), [mfa_settings.py](../backend/app/mfa_settings.py) |
| auth/MfaSignIn | Why can’t I resend the sign-in code again yet? | `signin-resend-wait` | [MfaSignIn.tsx](../frontend/src/components/auth/MfaSignIn.tsx), [mfa.py](../backend/app/mfa.py) |
| auth/AuthFlow | What if my recovery link no longer works? | `invalid-auth-link` | [AuthFlow.tsx](../frontend/src/components/auth/AuthFlow.tsx), [identity.py](../backend/app/identity.py) |
| auth/FirstPasswordChange | Why won’t the app accept my replacement password? | `password-requirements` | [FirstPasswordChange.tsx](../frontend/src/components/auth/FirstPasswordChange.tsx), [identity.py](../backend/app/identity.py) |
| profile/SecurityCenter | What do I do when my session has expired? | `session-ended` | [SecurityCenter.tsx](../frontend/src/components/profile/SecurityCenter.tsx), [session_security.py](../backend/app/session_security.py) |
| explore/Goals | Why is the app refusing my goal details? | `goal-fields` | [Goals.tsx](../frontend/src/components/explore/Goals.tsx), [routes_insights.py](../backend/app/routes_insights.py) |
| explore/Documents | My PDF is encrypted or has no text. How can I ask about it? | `unreadable-document` | [Documents.tsx](../frontend/src/components/explore/Documents.tsx), [extract.py](../backend/app/documents/extract.py) |
| qr/QrStudio | My demo QR image will not decode. What can I try? | `qr-image-rejected` | [QrStudio.tsx](../frontend/src/components/qr/QrStudio.tsx), [local_qr.py](../backend/app/local_qr.py) |
| qr/QrReviewSheet | Why can’t I confirm an edited payment amount from this signed code? | `qr-mismatch` | [QrReviewSheet.tsx](../frontend/src/components/qr/QrReviewSheet.tsx), [transfers.py](../backend/app/api/routes/transfers.py) |
| qr/QrStudio | My scan was rejected because the payload contained unsafe text. What do I do? | `unsafe-qr` | [QrStudio.tsx](../frontend/src/components/qr/QrStudio.tsx), [qr_security.py](../backend/app/qr_security.py) |
| activity/TransactionFilters | Why did my transaction date filter return an error? | `activity-range` | [TransactionFilters.tsx](../frontend/src/components/activity/TransactionFilters.tsx), [banking_queries.py](../backend/app/banking_queries.py) |
| explore/Cards | The card changed while I was reviewing an action. What now? | `card-state-changed` | [Cards.tsx](../frontend/src/components/explore/Cards.tsx), [products.py](../backend/app/products.py) |
| chat/Assistant | Why was my proposed new per-transfer amount refused? | `per-transfer-bank-cap` | [Assistant.tsx](../frontend/src/components/chat/Assistant.tsx), [customer_limits.py](../backend/app/customer_limits.py), [transfers.py](../backend/app/transfers.py), [posting.py](../backend/app/posting.py) |
| qr/QrCamera | My browser won’t let me use the camera to scan a payment code. What can I do? | `qr-camera-access` | [QrCamera.tsx](../frontend/src/components/qr/QrCamera.tsx), [vietqr.py](../backend/app/vietqr.py) |
| qr/BankPicker | Where do I look up the bank if I only have its short code? | `choose-bank` | [BankPicker.tsx](../frontend/src/components/qr/BankPicker.tsx), [vietqr.py](../backend/app/vietqr.py) |
| insights/ToolActivity | Where can I see which actions Nova tried in this conversation? | `chat-security-log` | [ToolActivity.tsx](../frontend/src/components/insights/ToolActivity.tsx), [security_events.py](../backend/app/security_events.py) |
| activity/Activity | How is the net cash flow on Activity calculated? | `activity-cash-flow` | [Activity.tsx](../frontend/src/components/activity/Activity.tsx), [banking_queries.py](../backend/app/banking_queries.py) |
| profile/SecurityGate | I just signed in for the first time. Why is the app asking me to create a PIN? | `pin-when` | [SecurityGate.tsx](../frontend/src/components/profile/SecurityGate.tsx), [TransactionPin.tsx](../frontend/src/components/profile/TransactionPin.tsx) |
| chat/ApprovalEvidence | Where do I see the reason for the verification wait and when I can continue? | `approval` | [ApprovalEvidence.tsx](../frontend/src/components/chat/ApprovalEvidence.tsx), [approval_view.py](../backend/app/approval_view.py) |
| Explore / Pay bills | Can I enter a bill from a different customer profile? | `bill-owner` | [Bills.tsx](../frontend/src/components/explore/Bills.tsx), [products.py](../backend/app/products.py) |

## Replaced topic IDs

Earlier conversations can still resolve these IDs to the current approved text.

| Previous ID | Current ID |
|---|---|
| `limits` | `view-limit` |
| `payees` | `review-payee` |
| `cards` | `card-list` |
| `support` | `create-ticket` |
| `bills` | `pay-bill` |
| `own-name` | `accounts` |
| `savings` | `savings-interest-detail` |
| `security` | `pin-when` |
| `qr-demo` | `pay-vietqr` |
| `qr-slip` | `pay-vietqr` |
| `filter-activity` | `find-payment` |
| `upload-file` | `documents` |
| `pin` | `pin-when` |
| `frozen-card-effects` | `freeze` |
| `change-limit` | `view-limit` |
| `daily-limit-setting` | `view-limit` |
| `savings-verification` | `withdraw-savings` |
| `replace-authenticator` | `authenticator-off` |
| `signin-backup` | `authenticator-off` |
| `signin-compare` | `authenticator-status` |
| `receive-qr` | `accounts` |
