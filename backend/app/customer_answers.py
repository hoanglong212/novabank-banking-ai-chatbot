"""Approved customer guidance. IDs are wire values; the bank owns every sentence."""
import json
import re

from . import faq

MENU = ('I can help with balances, transactions, bills, cards and transfer preparation. '
        'For questions outside those services, I have no approved information. You can open a support request in Help and support.')
# More specific safety/help topics win ties over generic product nouns.
_ENTRIES = (
    ('lost-card', 'Freeze the card now. Open Explore, Cards, select the missing card and choose Freeze card. Complete the review, then report the loss through Help & support.', 'lost card|lost my card|misplaced|stolen|missing card|lost my wallet'),
    ('unknown-charge', 'Report the unfamiliar debit through Explore, Help & support. Find its reference in Activity. If the card may still be in use by someone else, open Cards and choose Freeze card.', 'unknown charge|unrecognized|unauthorized|unfamiliar charge|dispute|charged twice|duplicate charge'),
    ('scam', 'Stop the conversation. Leave any code, QR or link they sent unused, and do not send money or share credentials. Open NovaBank yourself and report the request in Help and support.', 'scam|scams|fraud|phishing|suspicious|impersonation'),
    ('signin', 'Enter your username and password on the sign-in screen. Open the email code in the demo inbox and enter it on the verification screen. If your authenticator is enabled, you can use its code or choose Use an email code instead.', 'sign in|log in|login|signing in|locked out'),
    ('bills', 'Open Bills to check the provider, amount, due date and payment status. You can ask Nova to prepare an unpaid bill for review.', 'bill|bills|invoice|invoices|utility payment|due date'),
    ('cards', 'Open Explore, Cards and select your card. You can check its status and purchases, or choose Freeze or Unfreeze and complete bank verification.', 'cards|card details|card status|debit card|credit card|card purchases'),
    ('limits', 'Check the per-transfer limit in the banking app. You can ask Nova to prepare a limit change for your review.', 'limit|limits|transfer cap|ceiling'),
    ('payees', 'Open your saved recipients to review a payee. Verify the destination account and bank before confirming a transfer.', 'payee|payees|beneficiary|beneficiaries|saved recipient|saved recipients'),
    ('accounts', 'Open Profile and look under Accounts for your payment account number. You can also check the balance on the dashboard.', 'balance|balances|account labels|account nickname|my accounts'),
    ('savings', 'Open Savings to review your deposits. You can ask about your active savings principal or interest.', 'savings|interest|deposit balance'),
    ('tickets', 'Open Help and support to create a request or check a ticket and its replies.', 'ticket|tickets|track a request|file a complaint'),
    ('policy', 'Ask for a NovaBank policy by topic. Nova can look up published guidance and show its source.', 'policy|policies|rules|bank article|bank articles'),
    ('greeting', 'Welcome. How can I help you today?', 'hi|hello|hey|good morning|good afternoon|xin chao'),
    ('thanks', 'You’re welcome. You can ask another banking question here.', 'thanks|thank you|cam on'),
    ('goodbye', 'Goodbye. You can return to Assistant when you need help with your banking.', 'goodbye|bye|see you|tam biet'),
    ('wrong-transfer', 'Open Activity and find the transfer. Check its status and reference, then open a support request with that reference and explain the recipient error. A reversal is not guaranteed.', ''),
    ('missing-code', 'If you expected an email code, check the demo inbox. Use Resend on the verification screen when available. For authenticator verification, open your enrolled authenticator. Keep codes out of chat.', ''),
    ('profile-contact', 'In Profile, open your profile details and choose Email or Phone. Enter the new value there and complete verification. Keep contact details and codes out of chat.', ''),
    ('privacy', 'Open Profile, Security Center to review your sessions and sign-in history. Keep passwords and verification codes out of chat. For questions about access to your data, open a support request.', ''),
    ('declined-card', 'Open Cards to check the card status, then review the purchase in Activity. If the payment is unexplained or keeps failing, open a support request with the transaction reference if available.', ''),
    ('unavailable', 'NovaBank has no approved information confirming that service or policy in this demo. Open Help and support to ask about it.', ''),
    ('account-security', 'Open Profile, Security Center to review your sessions. End any unfamiliar session with Sign out session and Confirm sign out. Check Activity and the affected setting or saved recipient. Report the unauthorized access or change through Help & support.', ''),
    ('verify-message', 'Open the NovaBank app yourself and use Help and support to check the message. Keep passwords and verification codes out of replies.', ''),
    ('clicked-link', 'Close the page. Open the NovaBank app yourself, review Activity and your sessions in Security Center, and report what happened through Help and support. Keep passwords and codes out of the report.', ''),
    ('menu', MENU, 'help me with|what can you do|what can nova|capabilities|options'),
)
# Each description is also a selector label. Only the bank's fixed answer is displayed.
_TASKS = {
    'freeze': ('Temporarily freeze a card', 'Open Explore, Cards and select the active card. Choose Freeze card and complete the review. Purchases pause once the freeze takes effect.'),
    'unfreeze': ('Resume using a frozen card', 'Open Explore, Cards and select your frozen card. Choose Unfreeze card and complete the review before using it again.'),
    'find-payment': ('Find a payment in Activity', 'Open Activity. Use the search, dates and status filters to narrow the list, then select the transaction to see its status and reference.'),
    'receipt': ('Download a completed payment receipt', 'Open Activity and select the completed transaction. Choose Download PDF receipt to save its receipt.'),
    'statement': ('Download account activity for a period', 'Open Explore, Statements. Set From and To, select PDF document or CSV spreadsheet, then choose Download statement.'),
    'add-payee': ('Add a saved recipient', 'Open Explore, Accounts & recipients. Under People you pay choose Add a recipient. Enter the bank, account and nickname, then choose Verify and save recipient.'),
    'review-payee': ('Find or inspect a saved recipient', 'Open Explore, Accounts & recipients and find People you pay. Use Search saved recipients to find the name, bank or account number.'),
    'view-limit': ('Find the current transfer limit', 'Ask Assistant for your current per-transfer limit. You can check the amount before deciding whether to request a change.'),
    'change-limit': ('Request a change to the per-transfer limit', 'In Assistant, request a change to your per-transfer limit and give the new amount. Review the proposed change and complete the bank verification.'),
    'rename-account': ('Change an account nickname', 'Open Explore, Accounts & recipients. Find the account and choose Rename account. Enter the nickname and save it.'),
    'pin': ('Purpose and setup of the transaction PIN', 'Set your six-digit transaction PIN on the setup screen after first sign-in. If you are already in the app, open Profile, Security Center and choose Create PIN or Change PIN. Enter the PIN only in the bank form.'),
    'authenticator': ('Set up authenticator verification', 'Open Profile, Security Center and choose Set up authenticator. Follow the on-screen setup and enter the current code in the verification form. The authenticator can verify sign-ins and new recipients.'),
    'unexpected-code': ('An unrequested verification or login code', 'Do not share or enter the unsolicited code. Open the app yourself and review sessions in Profile, Security Center. Report the unexpected request through Help & support.'),
    'disclosed-secret': ('A password, transaction PIN or verification code has already been shared', 'Stop communicating with the recipient. Open Profile, Security Center and sign out unfamiliar sessions. If you shared your transaction PIN, use Change PIN there. Report the disclosure through Help & support and check Activity for unfamiliar payments. Keep the secret out of the report.'),
    'create-ticket': ('Open a support case', 'Open Explore, Help & support and choose New support request. Describe the issue without including passwords or codes, then choose Create ticket.'),
    'reply-ticket': ('Read or reply to an existing support case', 'Open Explore, Help & support. Select your ticket to read the conversation. To reply, enter your message and choose Send reply.'),
    'goal': ('Create a savings goal', 'Open Explore, Goals & calculator and choose Create goal. Enter the requested goal details and choose Create goal to save it.'),
    'not-loans': ('Loans, mortgages and borrowing', 'NovaBank does not offer loans or mortgages.'),
    'not-fx': ('Foreign exchange and foreign currency purchases', 'NovaBank does not offer currency exchange.'),
    'not-branches': ('Branch visits or physical counter service', 'NovaBank does not operate branches. For help in the app, open Explore, Help & support and choose New support request.'),
    'not-recurring': ('Standing orders and repeating transfers', 'NovaBank does not offer recurring payments. You can review and confirm an individual transfer in the app.'),
}
_TASKS.update({
    'alerts': ('Review notifications and mark alerts as read', 'Open Notifications from the bell on Home. Select a notification to read it. Use Mark all as read to clear the unread indicators.'),
    'past-chats': ('Reopen an earlier assistant conversation', 'Open Assistant and choose Conversations. Select the earlier conversation to reopen its messages.'),
    'savings-terms': ('Review savings terms before choosing a deposit', 'Open Explore, Savings. Review the available term and interest rate before entering your deposit amount.'),
    'own-name': ('Check the name on your customer profile', 'Open Profile to see your registered name. Under Accounts you can check which payment account belongs to you.'),
    'off-topic': ('Non-banking questions about weather, sport, culture or general knowledge', 'I can help with NovaBank banking questions.'),
    'personal-records': ('Find your own banking records', 'Open Activity for transactions, Explore for bills and Help & support for your support cases.'),
})
_TASKS.update({'filter-activity': ('Filter transaction history by date, status or text', 'Open Activity and choose Filter transactions. Set the dates and status or enter a search term, then choose Apply filters. Reset all clears the filters.'),
    'category': ('Correct a spending category on one transaction', 'Open the transaction in Activity. Under Spending category choose the category and select Save category.'),
    'alert-search': ('Find an unread alert or one type of notification', 'Open Notifications. Use Search alerts, Alert type or Unread only. Clear filters restores the full list.'),
    'alert-settings': ('Choose which notifications to receive', 'In Profile open Notification preferences. Change your selections, then choose Save notification preferences.'),
    'remove-chat': ('Delete an earlier assistant thread', 'Open Assistant, choose Conversations, then use Delete conversation on the thread you want to remove.'),
    'stop-response': ('Cancel a response while Assistant is working', 'While a response is being generated, select Stop response in the message composer.'),
    'remove-payee': ('Remove a previously saved recipient', 'Open Explore, Accounts & recipients. Find the person under People you pay, choose Remove, then review the Remove recipient? prompt.'),
    'rename-payee': ('Change the nickname of a saved recipient', 'Under Explore, Accounts & recipients find the person under People you pay. Choose Edit nickname, enter the new name and select Save nickname.'),
    'edit-goal': ('Update a savings target or its deposit', 'Open Explore, Goals & calculator. Find the goal and choose Edit goal to change its details.'),
    'remove-goal': ('Remove a savings goal', 'Open Explore, Goals & calculator. Select Remove goal on the relevant goal and review the confirmation.'),
    'calculator': ('Estimate savings interest or inspect a loan repayment schedule', 'Open Explore, Goals & calculator. Choose Savings calculator or Loan calculator, then enter the principal, months and annual rate. The calculation is an estimate.'),
    'budget': ('Set or edit a monthly spending budget', 'Open Explore, Spending & budgets. Choose Set budget or Edit, select a category and monthly limit, then choose Save budget.'),
    'open-savings': ('Open a fixed-term savings deposit', 'Open Explore, Savings and choose Open savings. Enter the deposit details, check the term and annual rate, then choose Review savings deposit.'),
    'withdraw-savings': ('Check an existing deposit and request a withdrawal', 'Open Explore, Savings. Check the deposit, its maturity and estimated interest. Choose Review withdrawal to review taking the money out.'),
    'saved-bill': ('Save a bill for reminders', 'Open Explore, Pay bills. Locate your bill and choose Save bill and remind me.'),
    'paid-bill': ('Inspect a paid bill and its linked payment', 'Open Explore, Pay bills and choose Paid bills. Open the bill and select View payment for the linked transaction.'),
    'card-repay': ('Review repayment of a credit card balance', 'Open Explore, Cards and select the credit card. Choose Repay credit balance and check the details under Review action.'),
    'card-purchase': ('Simulate a purchase on a demo card', 'In Explore, Cards, select the card and choose Simulate purchase. Review the details under Review action.'),
    'upload-file': ('Upload a text PDF, TXT or Markdown file and ask a question', 'In Explore, Documents choose Upload a document. Once it is ready, choose Ask about document and type your question. A scanned PDF needs a text version.'),
    'delete-file': ('Delete a previously uploaded file', 'Open Explore, Documents. Find the file and choose Delete.'),
    'approval': ('Review or decline an assistant proposal', 'Open the proposal in Assistant and check the proposed details. Bank review checks shows the risk assessment and the sources of the payment details when available. If verification must wait, the review shows the time in Vietnam. Choose Decline to reject the proposal or continue to bank verification.'),
    'receive-qr': ('Show a QR code so someone can pay you', 'Open QR and choose My QR code. The receive-money code identifies your payment account. Open QR text to view the sharing text.'),
    'qr-slip': ('Read a payment QR image and check its transfer slip', 'Open QR and choose Upload image, or attach the image in Assistant. Check the bank, account, amount and message. Continue starts the reviewed transfer.')})
_TASKS.update({
    'about-nova': ('Name or identity of the automated bank assistant', 'I am Nova, NovaBank’s automated banking assistant. I can explain app features and help you review your bank records and proposed actions.'),
    'pay-bill': ('Steps to pay an unpaid bill in the app', 'Open Explore, Pay bills and select Review payment on the unpaid bill. Check the provider and amount, choose the funding account, and select Continue to verification. Complete verification in the bank screen.'),
    'transfer-internal': ('Send money between accounts at NovaBank', 'Open Transfer, select NovaBank as the destination bank, and enter the recipient account and amount. Review the destination and total debit, then complete the bank verification.'),
    'transfer-other-bank': ('Send money to a recipient at a different bank', 'Open Transfer and select the recipient’s bank. Enter the destination account and amount. Review the bank, recipient details, fee and total debit before completing bank verification.'),
    'transfer-fees': ('Find the transfer fee or the full debit before confirming', 'Check Fee and Total debit on the transfer review. NovaBank uses the bank’s current fee setting when creating a draft.'),
    'pay-vietqr': ('Use a payer’s scanner or image upload to pay a recipient by VietQR', 'Open QR and scan the recipient’s code or choose Upload image. Check the bank, account, amount and message on the transfer slip. Use Continue when ready to review and verify the payment.'),
    'file-types': ('Accepted formats and size of uploaded documents', 'Documents accepts PDFs with selectable text, TXT files and Markdown files up to 5 MiB each. Once the file is ready, choose Ask about document. Use a text version if the PDF is scanned.'),
    'signin-compare': ('Compare an email verification code with an enrolled authenticator', 'An email code comes from the bank and appears in the demo inbox. An enrolled authenticator generates a rotating code in your app. Enter the code on the sign-in verification screen. Email remains available as a fallback.'),
    'authenticator-off': ('Disable an already enrolled authenticator', 'In Profile, Security Center, select Disable authenticator. Enter your current password, then enter the email confirmation code and choose Confirm disable. Email verification remains required.'),
    'pin-forgot': ('Set a replacement when the transaction PIN is forgotten', 'If you can sign in, open Profile, Security Center and choose Change PIN. Use your current password and set a new six-digit PIN. If you cannot sign in, recover access from the sign-in screen first.'),
    'pin-when': ('Which transfers require a transaction PIN or other verification', 'Transfers to verified recipients can use your transaction PIN once it is set. A new recipient requires additional verification. Follow the confirmation screen for the method this payment needs.'),
    'frozen-card-effects': ('What a frozen card changes for card purchases and account transfers', 'A freeze pauses purchases made with that card. Incoming transfers go to your payment account. Check the account in Activity for an expected incoming payment.'),
    'card-recovered': ('A locked card has been found after a suspected loss', 'If the card stayed in your possession and there is no unfamiliar activity, you can review unfreezing it in Explore, Cards. If another person may have had the card, keep it frozen and report what happened through Help & support.'),
    'suspicious-message': ('Suspicious message containing a link that the customer has not opened', 'Leave the link unopened. Open NovaBank yourself and report the message in Help & support. Do not share credentials or verification codes.'),
    'bill-providers': ('Which billers are supported, or can I add a provider?', 'You cannot add a new provider in this demo. Open Explore, Pay bills to see the fictional electricity, water, internet and mobile providers. Use Save bill and remind me to save an existing unpaid bill.'),
    'daily-limit-setting': ('Can a customer change the daily sending limit?', 'Customers cannot change the daily transfer limit. It is a bank setting. You can ask Nova to check your daily allowance or request a change to your separate per-transfer limit.'),
    'transfer-timing': ('External transfer settlement, processing time or instant delivery', 'External transfers in this demo are simulated and can remain pending before settlement. Check Activity for the transfer status. A pending transfer does not confirm delivery.'),
    'transfer-types': ('Difference between a transfer within the bank and a transfer to another institution', 'An internal transfer goes to a NovaBank payment account. An external transfer uses another bank selected in the Transfer form. Check the bank and destination account on the review screen.'),
    'transfer-note': ('Add a memo, purpose or optional description to a transfer', 'In Transfer, enter the note in the optional Content field before selecting Continue. Check it under Note on the transfer review.'),
    'savings-verification': ('PIN or verification when withdrawing savings', 'Open Explore, Savings and choose Review withdrawal. The bank confirmation shows which verification method applies, including the transaction PIN when required. Enter it only in that confirmation.'),
    'signin-backup': ('Lost access to the authenticator app, recovery or backup sign-in codes', 'NovaBank does not issue a set of backup sign-in codes. Select Use an email code instead on the sign-in verification screen and use the code from the local demo inbox.'),
    'ticket-attachments': ('Add a screenshot, document or other file to a support ticket', 'Create the request in Explore, Help & support. Open the ticket and use Attachments to add a PNG, JPEG, PDF or text file up to 2 MB. Closed tickets cannot accept files.'),
    'ticket-timing': ('Expected support response time or service-level guarantee', 'The app does not give a promised reply time. Open the case in Explore, Help & support to see its status and any replies.'),
    'ticket-close': ('Close or mark a support ticket resolved as a customer', 'Customers cannot change a ticket’s status themselves. Open the ticket in Explore, Help & support and send a reply to let staff know the issue is resolved.'),
    'verify-payee': ('Verification or trust for a newly saved recipient', 'Saving a recipient does not verify them for transfers. Check the bank and account on your next transfer and complete the new-recipient verification shown by the bank.'),
    'card-list': ('Find the screen that lists both debit and credit cards', 'Open Explore, Cards to see the debit and credit cards on your profile. Each card has its own status and Card history.'),
    'signin-protection': ('Browser sign-in verification and session controls', 'Browser sign-in uses your username, password and a verification code. You can use an enrolled authenticator or an email code. Review sign-in activity and end other sessions in Profile, Security Center.'),
    'savings-interest-detail': ('See the interest breakdown, rate or projection for each term deposit', 'Open Explore, Savings and find the deposit. It shows the annual rate, term, maturity and projected interest or interest paid. Early withdrawal returns the principal without interest.'),
    'card-cancellation': ('Permanently cancel a card or compare cancellation with a freeze', 'The app has no permanent card cancellation control. Freezing pauses purchases and can be undone from Explore, Cards. Contact Help & support about permanent cancellation.'),
    'balance-terms': ('Difference between posted available balance and a pending payment', 'The available posted balance reflects completed postings. A pending transfer has not posted, so check its status in Activity separately. View your payment account balance on the dashboard.'),
    'lost-device': ('A missing or stolen phone or computer that can access the banking app', 'From a device you trust, open NovaBank and end the missing device’s session in Profile, Security Center. Review Activity for unfamiliar transactions and report the device loss through Help & support.'),
    'unsafe-download': ('Already downloaded an unexpected file from a suspicious message or source', 'Do not open the file or follow any prompts it displays. If you opened it or entered credentials, use another device you trust to review NovaBank sessions and Activity. Report what happened through Help & support.'),
    'fx-account': ('Open a payment account in a currency other than VND', 'NovaBank does not offer foreign-currency accounts. The demo payment accounts use VND.'),
})
# Keep stable wire IDs for saved conversations and narrow their labels to one decision.
_TASKS.update({
    'card': ('Unavailable card reactivation or disabled card controls', 'Check the card status in Explore, Cards. If it is frozen and you recognize its activity, review Unfreeze and complete verification. If the action is unavailable or the activity looks unfamiliar, contact Help & support.'),
    'tickets': ('Locate previously filed cases and read their status', 'Existing support requests appear in Explore, Help & support. Select a case to read its status and replies.'),
    'transaction': ('Check the result of a transfer prepared in chat', 'A transfer prepared in Assistant shows its bank status in the conversation. Ask whether it went through, or check the reference in Activity. Pending means an interbank transfer is still processing.'),
    'password-exposed': ('Password entered on a fake site or exposed to a fake app', 'Use a trusted device to change the exposed password in Profile, or use Forgot password on the sign-in screen. In Security Center, end unfamiliar sessions. Check Activity and report the exposure through Help & support.'),
    'card-details-copied': ('Card skimmed, copied or used by someone else while still in hand', 'Freeze the affected card in Explore, Cards and complete the review. Check Activity for unfamiliar purchases and report their references in Help & support. Keep the card frozen while support reviews the issue.'),
    'paid-altered-qr': ('Payment already sent using a substituted QR code', 'Check the payment in Activity and copy its transaction reference. Report the reference and the incorrect QR destination through Help & support. A reversal is not guaranteed.'),
    'forwarded-funds': ('Pressure to forward or return an unexpected incoming payment', 'Leave the money in your account and do not forward or return it to the person contacting you. Open NovaBank yourself and contact Help & support with the incoming payment reference.'),
    'email-compromised': ('Someone else controls the mailbox used for bank sign-in', 'Secure your email account with the email provider from a trusted device. Change your contact email in Profile and complete bank verification. Review bank sessions in Security Center and contact Help & support if you cannot complete the change.'),
    'details-misused': ('Bank account details used at another service without permission', 'Report the misuse through Help & support in the bank app and contact the other service through its official channel. Review Activity for unfamiliar debits and report their references.'),
    'not-international': ('International wires or transfers to overseas bank accounts', 'International transfers are unavailable in this demo. The transfer form supports the listed domestic banks.'),
    'password-recovery': ('Recover access after forgetting a sign-in password', 'Choose Forgot password on the sign-in screen and enter the registered email address. Open the reset message in the demo inbox and choose a new password. The reset link is single-use and expires after 15 minutes.'),
    'register': ('Create a demo login and verify an email address', 'Register from the sign-in screen with a username, display name, email and password. Confirm the password and open the verification message in the demo inbox.'),
    'change-password': ('Change a known login password while signed in', 'You can change your password from Profile. Select Password, enter the new password and your current one, then continue to verification.'),
    'case-closed-reply': ('Continue a support issue after the case has closed', 'A closed ticket cannot accept replies or attachments. Open a new support request if you need further help.'),
    'authenticator-status': ('Check whether an authenticator is enrolled for this account', 'Chat cannot verify whether your authenticator is enabled. Open Profile, Security Center to check its current status.'),
    'qr-camera-access': ('Camera permission denied, camera busy or no camera when scanning a QR', 'Allow camera access in your browser and select Retry camera. If another app is using the camera, close it and try again. You can upload a QR image if no camera is available.'),
    'choose-bank': ('Search the bank directory by name or code', 'Open the bank list and search by bank name, short name or code. Select the matching bank. If there is no match, check the spelling or try its code.'),
    'chat-security-log': ('See which actions Nova attempted in this conversation', 'Open the Security log in Assistant to see the latest six tool events. Each entry shows the action and whether the bank allowed it. A blocked entry gives the reason.'),
    'activity-cash-flow': ('How the Activity summary calculates net cash flow', 'Net cash flow is completed money in minus completed money out for the recent transactions in the summary. Open Activity to see the two totals. Pending and failed transactions do not contribute to either total.'),
    'upload-list': ('Find your own uploaded documents and their status', 'Chat cannot list or count your uploaded files. Open Explore, Documents to see your uploads and their status.'),
    'pin-updated-date': ('Availability of the date a transaction PIN was changed', 'The PIN change date is not available in chat. Profile, Security Center shows whether a transaction PIN is set. Contact Help & support if you need to check a previous change.'),
})
_TASKS.update({
    'payments': ('Prepare a transfer through Assistant and review it at the bank', 'Ask Nova to prepare a transfer with the amount and recipient account. Open Review transfer to check the destination, fee and total debit. A new recipient requires fresh authenticator and email codes. Set your transaction PIN during this flow if needed. Later transfers to verified recipients can use your PIN.'),
    'document-status': ('Understand processing, interrupted or unavailable uploads', 'Wait for Ready before asking about a document. If it is processing, refresh the list shortly. If the check was interrupted, upload the same file to try again. An unavailable or unsupported file cannot be used for chat.'),
    'document-count-limit': ('Document storage full when uploading another file', 'You can keep up to 20 documents. Open Explore, Documents and delete a file you no longer need before trying another upload.'),
    'statement-range': ('Statement export rejected for date range or too many transactions', 'Select an ordered date range of at most one year. An export can contain at most 10,000 transactions. Shorten the range and download again if the statement is too large.'),
    'payee-duplicate': ('Recipient already saved or duplicate destination', 'The same bank and account cannot be saved twice for one customer. Search People you pay for the existing recipient. You can edit its nickname.'),
    'phone-format': ('Registered phone number format rejected', 'Enter 9 to 15 digits, optionally preceded by a plus sign. Enter the replacement in Profile and complete verification there.'),
    'transfer-burst': ('Transfer blocked after several recent completed transfers', 'NovaBank checks how many transfers you completed in the previous ten minutes. After five, wait until an earlier transfer falls outside that window before retrying. Check Activity first to see which transfers completed.'),
    'recipient-entry': ("Recipient details rejected during saving", "Choose a supported bank, enter the account and give the recipient a nickname. For another bank the account number must contain 6 to 19 digits. For NovaBank, choose an active destination account."),
    'recipient-lookup-wait': ("Wait after too many recipient lookups", "The bank temporarily limits repeated recipient lookups. Wait for the retry time shown before trying again."),
    'confirmation-expired': ("Expired, exhausted or already used bank confirmation", "A confirmation can expire or be exhausted and cannot be used twice. Check the action status before retrying. Request a new confirmation if it is still needed."),
    'transfer-funding': ("Insufficient funds or inactive funding account", "Choose an active payment account and check that it covers the total debit, including the fee. Review the amount and destination again before confirming. You cannot transfer back to the same account."),
    'pin-format': ("Rejected transaction PIN format", "Choose a six-digit transaction PIN. The bank rejects a single digit repeated six times and sequences of consecutive digits in either direction. Enter it only in the bank form."),
    'replace-authenticator': ("Replace an enrolled authenticator", "Disable the existing authenticator in Profile, Security Center before enrolling a replacement. Complete the disable verification, then set up and verify the new authenticator."),
    'signin-resend-wait': ("Sign-in code resend cooldown and exhausted challenge", "Wait at least 30 seconds before requesting another sign-in code. If the app says the challenge has no resends left, start sign-in again."),
    'invalid-auth-link': ("Expired or invalid recovery or verification link", "Request a new link on the sign-in screen if the existing link is invalid or expired. Use the new message in the demo inbox."),
    'password-requirements': ("New or replacement sign-in password rejected", "Choose a stronger password between 15 and 128 characters. Enter it in the bank form and confirm it where requested."),
    'session-ended': ("Bank session expired or revoked", "Sign in again when a session has expired or been revoked. After signing in, use Security Center to review your active sessions."),
    'goal-fields': ("Invalid goal amount, name, date or linked deposit", "Enter a goal name, a valid target date if provided, and a target between 1,000 and 1,000,000,000 VND. If you link a savings deposit, choose an active one."),
    'unreadable-document': ("PDF rejected because content cannot be extracted", "Use a readable PDF with selectable text or upload a supported text file. An encrypted, invalid or image-only PDF cannot be read as document text. Shorten a document if the reader reports too many pages or too much content."),
    'qr-image-rejected': ("Invalid simulator QR image, oversized or from another server", "Use the original NovaBank demo PNG or paste its QR text. The demo QR image decoder accepts images up to 2 MB. A code signed by another server cannot be used as a local demo code."),
    'qr-mismatch': ("Signed QR recipient or amount mismatch", "The destination must match the signed QR, and an amount fixed by the signed code must match as well. Check the original slip. Get verified payment details from the recipient before starting a different transfer."),
    'unsafe-qr': ("QR rejected because payment fields contain unsafe content", "Leave the rejected code unused. Obtain verified payment details independently and review them in the app. Report a suspicious code through Help & support."),
    'activity-range': ("Invalid activity date range or empty search", "Set the start date on or before the end date. Apply the filters again, or reset them to see the full list."),
    'card-state-changed': ("Card action rejected after state changes", "Refresh the card and check its current status before starting a new review. A frozen card cannot make a simulated purchase. A credit purchase cannot exceed the credit limit."),
    'per-transfer-bank-cap': ("Requested per-transfer cap above bank maximum", "Your individual cap cannot exceed the bank maximum. Ask Nova to check your current limit, then request an amount within the bank limit for review."),
    'savings-minimum': ('Minimum initial deposit and supported savings terms', 'A new savings deposit requires at least 100,000 VND. Choose a term of 3, 6 or 12 months in Explore, Savings, then review the annual rate and funding account.'),
    'savings-closed': ('Withdrawal rejected because a savings deposit is closed', 'A closed savings deposit cannot be withdrawn again. Check its status under Explore, Savings.'),
    'bill-already-paid': ('An unpaid-bill review says the invoice is already paid', 'An invoice that is already paid cannot be paid again. Open Paid bills and choose View payment to check the linked transaction.'),
    'credit-repayment-amount': ('Credit repayment amount rejected or above debt', 'A repayment must be positive and cannot exceed the outstanding credit balance. Select the credit card in Explore, Cards and review the repayment amount.'),
    'ticket-file-limit': ('Support attachment rejected because of size, type or quantity', 'An open ticket accepts up to five attachments. Each file must be a nonempty PNG, JPEG, PDF or UTF-8 text file of at most 2 MB. Check that the contents match the file type.'),
    'new-recipient-cap': ('Transfer above the bank limit for a first-time recipient', 'A transfer to a new recipient is limited to 10,000,000 VND. Check the destination and amount before submitting it for verification.'),
    'transfer-expiry': ('Lifetime of an unconfirmed transfer draft', 'A transfer draft expires five minutes after creation. If it expires, review the transaction status before preparing a fresh transfer.'),
    'signin-lockout': ('Temporary sign-in lock after repeated failed attempts', 'Repeated failed sign-in attempts can temporarily lock sign-in. Wait for the retry time shown, then sign in with the correct credentials.'),
    'services-search': ('Locate a service from the Explore directory', 'Explore lists the banking services. Enter a service name in Search services. Try a shorter term if the search has no matches.'),
    'spending-overview': ('Monthly income, spending and net flow charts', 'Explore, Spending & budgets shows income, spending and net flow for the selected month. Choose the month to review its spending by category and monthly budgets.'),
    'help-topics': ('Browse published help articles in the app', 'Open the help topics in Explore and search for a subject. Choose Read on the matching article. If no article answers the question, create a support request.'),
    'read-account-image': ('Read account details from an image without a payment QR', 'In QR choose Read account details from an image and select the picture. Check the bank and account number before continuing. If the details are unclear, stop and enter them manually.'),
    'document-summary': ('Summarize a selected uploaded document', 'Open Explore, Documents and choose a ready file. Select Summarize this document to ask Nova for a summary based on that file.'),
    'demo-inbox': ('Browse messages in the local demo verification inbox', 'Open the demo inbox from the verification screen. Select the relevant message and enter its code only in the bank verification form.'),
    'profile-display-name': ('Change the display name shown on a banking profile', 'Choose Display name under Profile, Personal details. Enter the new value and current password, then continue to verification.'),
})
# Old wire IDs can appear in stored conversations and approved FAQ references.
# They resolve to the same approved text as their replacement, and introduce
# no additional choice in new conversations.
REPLACED_TOPICS = {
    'limits': 'view-limit',
    'payees': 'review-payee',
    'cards': 'card-list',
    'support': 'create-ticket',
    'bills': 'pay-bill',
    'own-name': 'accounts',
    'savings': 'savings-interest-detail',
    'security': 'pin-when',
    'qr-demo': 'pay-vietqr', 'qr-slip': 'pay-vietqr',
    'filter-activity': 'find-payment',
    'upload-file': 'documents',
    'pin': 'pin-when',
    'frozen-card-effects': 'freeze',
    'change-limit': 'view-limit',
    'daily-limit-setting': 'view-limit',
    'savings-verification': 'withdraw-savings',
    'replace-authenticator': 'authenticator-off',
    'signin-backup': 'authenticator-off',
    'signin-compare': 'authenticator-status',
    'receive-qr': 'accounts',
}
_TASKS.update({
    'view-limit': ('Check transfer caps, change the per-transfer limit and understand daily resets', 'You can change your per-transfer limit, and the bank sets your daily allowance. A payment must fit both the per-transfer cap and the remaining daily allowance. The daily allowance resets at midnight Vietnam time. Ask Nova to check your limits or request a new per-transfer cap and complete the bank review.'),
    'review-payee': ('Find a saved payee and check the stored destination', 'Saved recipients are listed in Explore, Accounts & recipients under People you pay. Search by name, bank or account number. Check the destination account and bank before confirming a payment.'),
    'card-list': ('Find debit and credit cards, their status and purchase history', 'Explore, Cards lists the debit and credit cards on your profile. Select a card to check its status and Card history. Purchases and controls belong to the selected card.'),
    'create-ticket': ('Contact staff by opening a new support case', 'Contact the bank through Explore, Help & support. Choose New support request, describe what happened and include the transaction reference for a payment issue. Choose Create ticket and check the case for replies. Keep passwords and codes out of the request.'),
    'pay-bill': ('Inspect and pay an unpaid invoice', 'Open Explore, Pay bills to check the provider, due date, amount and payment status. Select Review payment on an unpaid bill and choose the funding account. Continue to verification and confirm on the bank screen. You can also ask Nova to prepare an unpaid bill for review.'),
    'accounts': ('Find your payment details or share your demo receive QR', 'Give the payer your registered account-holder name, NovaBank and your payment account number. Check the name and number in Profile or Explore, Accounts & recipients. To share the code within the demo, open QR and choose My QR code. This simulator cannot receive a real transfer from another bank.'),
    'savings-interest-detail': ('Review terms, principal and earnings on existing deposits', 'Explore, Savings lists your deposits. Select an existing deposit to see its term, annual rate, maturity and projected or paid interest. Ask Nova for active savings principal. Early withdrawal returns the principal without interest.'),
    'pin-when': ('What the transaction PIN protects and where to set it', 'Your six-digit transaction PIN can verify transfers to verified recipients. Viewing your balance does not require it. A new recipient requires authenticator and email verification. Set the PIN during setup or go to Profile, Security Center and choose Create PIN or Change PIN. Enter it only in the bank verification form.'),
    'pay-vietqr': ('Scan or upload a payment QR and check the resulting transfer slip', 'Open QR to scan the recipient code or upload its image. Assistant also accepts PNG, JPEG or WebP images of simulator QR codes. Check the bank, account, amount and message on the slip. If a transfer slip is available, continue to review and verify only if the details match your intended payment. A details-only preview does not start a payment.'),
    'find-payment': ('Search and filter transaction history to locate a particular payment', 'Open Activity and choose Filter transactions. Search by reference, account or description, set the dates and status, then choose Apply filters. Open the matching transaction for its status and reference. Reset all restores the full list.'),
    'documents': ('Attach or upload a file and ask about its contents', 'Upload one file in Explore, Documents or use the paperclip in Assistant. Use a PDF with selectable text, TXT or Markdown, up to 5 MiB (shown as 5 MB) and at most 50 PDF pages. Wait for Ready, choose Ask about document and enter a specific question. Nova cites the selected file.'),
    'freeze': ('Pause card purchases while keeping account services available', 'Freezing a card stops new purchases on that card once you confirm the freeze. In Explore, Cards, select the card, choose Freeze card and complete the review. Incoming money can still reach your payment account and your savings remain available.'),
    'withdraw-savings': ('Withdraw a term deposit, including early withdrawal and verification', 'You can withdraw a term deposit to its original account. Early withdrawal returns the principal without interest. Open Explore, Savings, select the deposit and choose Review withdrawal. Check the amount, then complete the verification shown on the bank confirmation screen. Depending on your security settings, the bank can ask for your authenticator or transaction PIN.'),
    'authenticator-off': ('Replace an authenticator or regain sign-in when the old app is lost', 'If your old authenticator is unavailable, choose Use an email code instead at sign-in and get the code from the demo inbox. In Profile, Security Center, select Disable authenticator. Enter your current password and confirm with the separate email code. Choose Set up authenticator, enroll the replacement app and verify its generated code.'),
    'authenticator-status': ('Check authenticator status and choose between email and app codes', 'With an enrolled authenticator you can sign in using either its code or an email code. Choose Use an email code instead on the sign-in verification screen for email. Chat cannot verify whether your authenticator is enabled. Open Profile, Security Center to check its current status.'),
    'bill-owner': ('Whether you can pay a bill registered to someone else', 'You can pay only a bill already listed for your customer profile. Open Explore, Pay bills to check the provider and customer code before reviewing payment. You cannot enter another person’s customer code to add their bill.'),
})
ANSWERS = {key: answer for key, _, answer, _ in faq.FAQ}
ANSWERS.update({key: answer for key, answer, _ in _ENTRIES})
ANSWERS.update({key: answer for key, (_, answer) in _TASKS.items()})
ANSWERS.update({old: ANSWERS[new] for old, new in REPLACED_TOPICS.items()})
TOPICS = {key: phrases.split('|') for key, _, phrases in _ENTRIES if phrases}
TOPICS.update({key: [faq.fold(p) for p in phrases] for key, _, _, phrases in faq.FAQ})
TOPICS['payments'] += ['transfer', 'transfers', 'send money', 'chuyen tien']
TOPICS['card'] += ['card is blocked', 'card is frozen']
TOPICS['transaction'] += ['activity', 'transaction', 'transactions', 'payment history']
TOPICS['qr-demo'] += ['qr', 'qr code']
TOPICS['documents'] += ['upload', 'document', 'attachment']
TOPICS['security'] += ['password', 'verification codes', 'codes']
TOPICS['support'] += ['help desk', 'customer support', 'customer service', 'support team', 'need support', 'reach support', 'get support']
TOPICS['greeting'] += ['good evening']
TOPICS['thanks'] += ['cheers', 'that helped', 'very helpful', 'was helpful']
TOPICS['goodbye'] += ['never mind', 'nevermind']
TOPICS['tickets'] += ['complain', 'complaint', 'complaints']
SELECTORS = {'ANSWER:' + key: answer for key, answer in ANSWERS.items()}


# Wire descriptions are authored by the bank and never derived from a search result.
DESCRIPTIONS = {key: title for key, title, _, _ in faq.FAQ}
DESCRIPTIONS.update({key: title for key, (title, _) in _TASKS.items()})
DESCRIPTIONS.update({
    'lost-card': 'Lost or stolen card or wallet.',
    'unknown-charge': 'Unrecognized purchase, unknown debit or charge dispute.',
    'scam': 'Suspected fraud, unsolicited calls or requests for credentials.',
    'signin': 'Logging in, access problems or a locked account.',
    'bills': 'How to check or pay a utility invoice.',
    'cards': 'Managing a card, freezing or unfreezing it.',
    'limits': 'Transfer maximum, per-transfer cap or changing a limit.',
    'payees': 'Saving or managing frequent recipients.',
    'accounts': 'Finding account numbers, balances or account labels.',
    'savings': 'Reviewing deposits and interest.',
    'tickets': 'Complaints and tracking support requests.',
    'policy': 'Find an approved NovaBank rule or policy article.',
    'greeting': 'Hello or a social greeting.',
    'thanks': 'Thanks or positive feedback.',
    'goodbye': 'Ending the conversation or withdrawing a question.',
    'wrong-transfer': 'Money sent to the wrong recipient.',
    'missing-code': 'Expected verification code did not arrive.',
    'profile-contact': 'Updating registered phone or email.',
    'privacy': 'Privacy, access to personal data or chat confidentiality.',
    'declined-card': 'Card declined or payment card stopped working.',
    'documents': 'Uploading or asking about supported PDF, TXT and Markdown files, including attaching a file to chat.',
    'unavailable': 'Services absent from the demo, such as loans, physical branch visits or recurring payments.',
    'account-security': 'Someone may have accessed the account or signed in without permission.',
    'verify-message': 'Checking whether a message or email really came from the bank.',
    'clicked-link': 'Already followed or opened a suspicious link.',
    'menu': 'General capabilities and the services the assistant can help with.',
})
for _id, _description in list(DESCRIPTIONS.items()):
    _examples = TOPICS.get(_id, [])[:3]
    DESCRIPTIONS[_id] = _description + ('. Related wording: ' + ', '.join(_examples) if _examples else '. ' + ANSWERS[_id].split('. ')[0])
SAFETY_TOPICS = {'scam', 'lost-card', 'unknown-charge', 'wrong-transfer',
                 'account-security', 'verify-message', 'clicked-link'}


# Each tuple requires evidence for every concept, in either word order.
_RULES = (
    ('clicked-link', r'click(?:ed)?|opened|followed|visited|tapped', r'link|url|website', r'bank|message|text|email|suspic\w*|strange|fake|phish\w*|scam'),
    ('account-security', r'account|session|sign in|login', r'someone else|somebody else|taken over|hacked|compromised|without (?:my )?permission|unrecognized login'),
    ('verify-message', r'email|message|text|sms', r'authentic|genuine|legitimate|really from|actually from|verify the sender'),
    ('wrong-transfer', r'wrong|incorrect|unintended|mistake|accidentally|mistakenly', r'recipient|payee|person|beneficiary|destination|account', r'transfer(?:red)?|sent|paid|payment|money|wired'),
    ('unknown-charge', r'purchase|charge|transaction|payment', r'(?:never|didn t|did not) (?:ma[kd]e|authori[sz]e|approve)|wasn t me|not mine|not me|don t recogni[sz]e|do not recogni[sz]e|unrecogni[sz]ed|unauthori[sz]ed|unfamiliar'),
    ('scam', r'call(?:ed|er)?|phone|rang|text(?:ed)?|message|sms|email', r'claim(?:ed|ing|s)?|pretend(?:ed|ing|s)?|posing|impersonat\w*|strange|odd|suspect\w*|suspicious|fake|unexpected'),
    ('scam', r'call(?:er|ed)?|rang|stranger|messag\w*|text(?:ed)?|sms', r'ask(?:ed|s)?|want(?:ed|s)?|request(?:ed|s)?', r'otp|code|passcode|password|pin'),
    ('scam', r'caller|called|phoned', r'bank|banker', r'claimed|says|said|asked'),
    ('lost-card', r'card|wallet|purse', r'lost|missing|stolen|misplaced|gone|can t find|cannot find'),
    ('declined-card', r'card|purchase|checkout', r'declin\w*|reject\w*|fail\w*|wouldn t work'),
    ('cards', r'card', r'freeze|unfreeze|unlock|lock|thaw|suspend|reactivate'),
    ('missing-code', r'code|otp', r'missing|resend|no code|never (?:got|arrived|came|received)|(?:not|didn t|hasn t) (?:receive[ds]?|get|arriv\w*|come)|can t find|still waiting'),
    ('privacy', r'chat|assistant|data|conversation|information', r'safe|private|privacy|secure|security'),
    ('privacy', r'data|conversation|information|chats?', r'who|access'),
    ('profile-contact', r'change|update|edit|replace|new', r'phone|mobile|email|e mail'),
    ('accounts', r'account', r'number|identifier'),
    ('support', r'human|agent|person|representative|staff|someone', r'talk|speak|contact|reach|connect'),
    ('support', r'app|application', r'crash\w*|broken|freez\w*|hangs'),
    ('unavailable', r'payment|transfer|bill', r'schedule\w*|recurring|automati\w*|future dated'),
    ('unavailable', r'close|delete|terminate|shut', r'account'),
    ('unavailable', r'loan|mortgage|branch(?:es)?|apple pay|google pay|mobile wallet'),
    ('unavailable', r'card', r'abroad|overseas|internationally|foreign country'),
    ('unavailable', r'insur\w*|guarantee\w*', r'money|funds|deposit\w*|savings|balance'),
)
_RULES = tuple((topic, tuple(re.compile(r'\b(?:' + pattern + r')\b') for pattern in concepts))
               for topic, *concepts in _RULES)


def fallback_id(question):
    exact = faq.exact_question(question)
    if exact:
        return exact
    words = ' '.join(re.findall(r'\w+', faq.fold(question)))
    if words == 'support':
        return 'support'
    for topic, concepts in _RULES:
        if all(concept.search(words) for concept in concepts):
            if topic == 'missing-code' and faq.search(question, topics={'scam': TOPICS['scam']}):
                return 'scam'
            return topic
    return faq.search(question, topics=TOPICS) or 'menu'


DISPLAY_SAFETY = SAFETY_TOPICS | {'password-exposed', 'card-details-copied', 'paid-altered-qr', 'forwarded-funds',
                                  'email-compromised', 'details-misused', 'unexpected-code', 'disclosed-secret', 'suspicious-message', 'card-recovered',
                                  'lost-device', 'unsafe-download'}
_DISPLAY_RULES = (
    ('password-exposed', r'password', r'typed|entered|exposed|saw|captured|used|pasted', r'fake|phishing|bogus|malicious|impostor'),
    ('card-details-copied', r'card', r'skimmed|cloned|copied'),
    ('card-details-copied', r'card', r'charge|charged|used|purchase', r'possession|still have|still holding|in my wallet|in my pocket'),
    ('forwarded-funds', r'money|funds|deposit|payment|transfer', r'unexpected|unexpectedly|stranger|mistake|unknown', r'forward|send.{0,15}(?:on|back)|return'),
    ('email-compromised', r'email|mailbox|inbox', r'hacked|taken over|compromised|broke into|got into'),
    ('details-misused', r'bank|account', r'details|number|information', r'elsewhere|another service|different service'),
    ('unsafe-download', r'opened|ran|executed', r'attachment|installer|file', r'suspic\w*|fake|strange|unknown|unexpected'),
    ('scam', r'stranger|messag\w*|caller|social media', r'ask\w*|want\w*|tell\w*|told|sent',
     r'(?:viet)?qr|payment code', r'refund|rebate|prize|reward|cashback'),
    ('lost-device', r'phone|laptop|device|computer', r'novabank|banking app|bank account',
     r'stolen|missing|lost|took|snatched'),
    ('unsafe-download', r'download\w*|saved', r'attachment|file|installer', r'unknown|suspic\w*|shady|fake|phish\w*'),
    ('card-recovered', r'card', r'found|recovered|got back|turned up', r'froze|frozen|unfroze|lost|missing'),
    ('account-security', r'limit|payee|recipient|setting|profile|account', r'added|changed|updated',
     r'never (?:added|changed|requested)|didn t (?:add|change|request|do)|did not (?:add|change|request|do)|unfamiliar|unapproved|unauthori[sz]ed'),
    ('unknown-charge', r'purchase|debit|charge|transaction', r'without (?:me|my)|still (?:had|have)|while my card|didn t buy|never bought|not my purchase'),
    ('unknown-charge', r'purchase|debit|charge|transaction|payment', r'odd|strange|unfamiliar|unrecogni[sz]ed',
     r'noticed|saw|found|discovered|appeared|posted'),
    ('lost-card', r'card|wallet|purse', r'didn t return|hasn t come back|not returned|snatched|stole|grabbed'),
    ('disclosed-secret', r'password|code|pin|otp', r'gave|shared|disclosed|read aloud|told|entered|typed|pasted', r'someone|stranger|caller|fake|link|website|chat|form'),
    ('unexpected-code', r'code|otp|login challenge', r'unsolicited|unexpected|unrequested|never requested|didn t (?:request|ask)|did not (?:request|ask)'),
    ('unexpected-code', r'code|otp|login challenge', r'arrived|received|keeps? sending|repeatedly', r'not signing in|wasn t signing in|didn t sign in|did not sign in'),
    ('lost-card', r'card|wallet', r'left behind|left (?:my|it)|disappeared|retained|kept|taken|pickpocketed'),
    ('suspicious-message', r'message|text|sms|email|notification', r'link|url', r'prize|reward|refund|suspect\w*|suspicious|fake'),
    ('frozen-card-effects', r'card', r'freeze|frozen|lock|locked', r'receiv\w*|incoming', r'transfers?|payments?|funds?'),
    ('unfreeze', r'card', r'unfreeze|unlock|thaw|reactivate'),
    ('freeze', r'card', r'freeze|lock|suspend'),
    ('receipt', r'receipt', r'download|save|copy|print'),
    ('statement', r'statement', r'download|save|export|pdf|csv'),
    ('add-payee', r'payee|recipient|beneficiary', r'add|save|store|register'),
    ('review-payee', r'payee|recipient|beneficiary', r'review|find|search|inspect'),
    ('change-limit', r'limit|cap|ceiling', r'adjust|change|increase|raise|lower|reduce'),
    ('view-limit', r'limit|cap|ceiling', r'check|view|find|where'),
    ('not-loans', r'loan|loans|mortgage|mortgages'),
    ('not-fx', r'currency exchange|exchange (?:money|currency|euros|dollars)'),
    ('not-branches', r'branch|branches', r'visit|appointment|counter|physical|location'),
    ('not-recurring', r'standing order|recurring payment|recurring payments|repeating transfer'),
)

def qr_safety_report(question):
    words = faq.fold(question)
    return bool(re.search(r'\b(?:viet\s*)?qr\b', words) and (
        re.search(r'\b(?:tamper\w*|altered|modified|replaced|doctored|swapped|fake)\b', words)
        or re.search(r'\b(?:stranger|(?:someone|person) (?:i |we )?(?:do not|don.t|never) (?:know|met)|unknown sender)\b', words)
        and re.search(r'\b(?:sent|shared|gave|forwarded|received|from|messaged|texted)\b', words)
    ))


def unavailable_profile_topic(text):
    """Match a standalone question about a personal field the chat cannot read."""
    words = faq.fold(text).strip().rstrip('?.!')
    if not re.search(r'\b(?:i|my|me)\b', words) or re.search(r'[;?!\n]|\.\s', words):
        return None
    # Keep field availability separate from setup instructions, document questions
    # and reports of suspicious activity. Only standalone status/inventory requests apply.
    words = re.sub(r'^(?:can|could|would) you (?:please )?(?:check|tell me|see) (?:if|whether) ', '', words)
    words = re.sub(r'\b(?:currently|recently|right now|here|in the app|on my account)\b', ' ', words)
    words = ' '.join(words.split())
    enrollment = r'(?:an? |my )?authenticator(?: app)?'
    if re.fullmatch(r'(?:is my authenticator(?: app)? (?:enabled|on|active|set up)|'
                    r'(?:do i have|am i using) ' + enrollment +
                    r'(?: (?:enabled|enrolled|turned on|set up)| or (?:email|sign.in|verification) codes?)?)', words):
        return 'authenticator-status'
    files = r'(?:pdf |text |markdown )?(?:documents?|files?|pdfs?)'
    if re.fullmatch(r'(?:(?:which|what|how many) ' + files + r' (?:did i upload|have i uploaded)|'
                    r'(?:list|show)(?: me)? my (?:uploaded |saved )?' + files +
                    r'|(?:i|did i|have i) upload(?:ed)? (?:any |some )?' + files + ')', words):
        return 'upload-list'
    if re.fullmatch(r"(?:when (?:did i|was my)|what (?:was|is) the date (?:i|my)) "
                    r"(?:last )?(?:change(?:d)? my (?:transaction )?pin|(?:transaction )?pin (?:was )?(?:last )?changed)", words):
        return 'pin-updated-date'
    return None


def matched_display_topics(question):
    words = ' '.join(re.findall(r'\w+', faq.fold(question)))
    for topic, *patterns in _DISPLAY_RULES:
        if all(re.search(r'\b(?:' + pattern + r')\b', words) for pattern in patterns):
            yield topic


def display_topic(question):
    from .documents.binding import feature_topic
    if qr_safety_report(question):
        if re.search(r"\b(?:already (?:sent|paid)|i paid|i sent|payment went through)\b", faq.fold(question)):
            return 'paid-altered-qr'
        return 'scam'
    if unavailable := unavailable_profile_topic(question):
        return unavailable
    original = fallback_id(question)
    if asks_about_file_formats(question):
        return 'file-types'
    if original not in SAFETY_TOPICS:
        words = faq.fold(question)
        if re.search(r'\b(?:international|overseas|abroad|cross.border)\b', words) and re.search(r'\b(?:transfers?|wire|send)\b', words):
            return 'not-international'
        if re.search(r'\bauto[ -]?pay\b', words):
            return 'not-recurring'
    if asks_for_payment_steps(question):
        words = faq.fold(question)
        if re.search(r'\b(?:bills?|invoices?)\b', words):
            if re.search(r'\b(?:remind\w*|alerts?|notifications?)\b', words):
                return 'saved-bill'
            if re.search(r"\b(?:registered to|under (?:someone|another|a different)|another person.s|someone else.s|different customer)\b", words):
                return 'bill-owner'
        # Keep the general availability answer for a feature inquiry. Explicit
        # autopay and requests for steps have their own scheduling answer.
        if original == 'unavailable' and re.match(r'^(?:can|could) (?:i|we)\b', words):
            return original
        if re.search(r'\b(?:recurring|automati\w*|standing order)\b', words):
            return 'not-recurring'
        if re.search(r'\b(?:bill|invoice)s?\b', words):
            purpose = re.search(r'\b(?:check|view|find|review|inspect|pay(?:ing)?|settl(?:e|ing)|cover(?:ing)?|payment)\b', words)
            return 'pay-bill' if purpose and purpose[0].startswith(('pay', 'settl', 'cover')) else 'bills'
        if re.search(r'\b(?:another|different|external|outside|other)\b[^.!?]*\bbank\b', words):
            return 'transfer-other-bank'
    if original not in SAFETY_TOPICS and (feature := feature_topic(question, standalone=True)):
        return feature
    for topic in matched_display_topics(question):
        if original == 'clicked-link' and topic == 'suspicious-message':
            continue
        if original in SAFETY_TOPICS and topic not in DISPLAY_SAFETY:
            continue
        return topic
    return original


def immediate_id(question, fallback):
    if fallback in DISPLAY_SAFETY or fallback in {'authenticator-status', 'upload-list', 'pin-updated-date'}:
        return fallback
    if fallback in {'pay-bill', 'transfer-other-bank', 'not-recurring', 'not-international'} and asks_for_payment_steps(question):
        return fallback
    words = ' '.join(re.findall(r'\w+', faq.fold(question)))
    for topic in ('greeting', 'thanks', 'goodbye'):
        if words in TOPICS[topic]:
            return topic
    return None


# A record noun in a report is insufficient. Require a request addressed to the bank
# with a record as its object.
_RECORD = (r'(?:accounts?|balances?|transactions?|transfers?|purchases?|charges?|payments?|activity|history|'
           r'records?|bills?|invoices?|cards?|payees?|recipients?|beneficiar\w*|deposits?|spending|savings|limits?|'
           r'tickets?|cases?|help requests?|status)\b')
# Modifiers such as a date or a count can precede the record. An embedded
# how-to or purpose clause is not the direct object of the lookup.
_RECORD_OBJECT = r'(?:me\s+)?(?:(?!(?:how|why|what|if|whether|to|for|about|with|should)\b)\w+\s+){0,6}' + _RECORD
_LOOKUP = re.compile(r'(?:^|[.!?,;:]|\band\b)\s*(?:(?:can|could|would|will) you\s+)?(?:please\s+)?'
                     r"(?:(?:show|list|display|look up|pull up|check|review|i want to see|what (?:is|are)|what's|which)\s+"
                     + _RECORD_OBJECT + r'|(?:how much|how many|when (?:was|is|did|does|will)|any updates on)\b[^.!?,;:]*?\b' + _RECORD + r')')
_OWN_STATE = re.compile(r"^(?:are|is|was|were|has|have|did|do i have)\b[^.!?]*\bmy\b[^.!?]*\b" + _RECORD)
_OWN_INVENTORY = re.compile(r'\b(?:do i have|have i got|count)\b[^.!?]*\b' + _RECORD)
_PROCEDURE = re.compile(
    r"\b(?:how to|(?:what (?:are|were) )?(?:the )?steps (?:to|for)|"
    r"(?:need|want|would like) help (?:with )?(?:\w+ing|how to)|"
    r"(?:best|right|easiest|proper) way (?:to|of))\b")

_PAYMENT_STEPS = re.compile(
    r'\b(?:how (?:can|do|should|would) (?:i|we)|'
    r'(?:explain|walk me through|show me) (?:how|the steps)|how (?:does|would) (?:it|that|this) work)\b')


def receipt_for_latest_transaction(question):
    words = faq.fold(question)
    return (bool(re.search(r'\b(?:receipt|proof of payment)\b', words) and re.search(
                r'\b(?:latest|last|newest|most recent)\s+(?:(?:card|bank|bill|water|phone|electricity|internet|mobile|payment) )?'
                r'(?:payment|purchase|bill|transfer|transaction|receipt)\b', words))
            and not bool(re.search(r'\b(?:where|how) (?:can|do|should) i\b', words)))


def explicit_record_lookup(question):
    words = faq.fold(question).replace('’', "'")
    # A direct request to see owned rows can follow a sentence explaining why.
    # The possessive or date scopes the object to a specific set of records.
    view = re.search(r"(?:^|[.!?]\s+)(?:can|could|may) i (?:see|view) "
                     r"(?:my|our|today's|yesterday's) (?:\w+ ){0,3}" + _RECORD, words)
    return bool(view or _LOOKUP.search(words) or _OWN_STATE.search(words) or _OWN_INVENTORY.search(words)
                or receipt_for_latest_transaction(question))


def asks_for_payment_steps(question):
    words = faq.fold(question)
    procedure = (requests_instructions(question) and re.search(r'\b(?:can i|do i need|what happens if|walk (?:me|us) through|what (?:are the )?steps)\b', words)) or _PAYMENT_STEPS.search(words) or (_PROCEDURE.search(words) and not explicit_record_lookup(question))
    return bool(procedure and re.search(
        r'\b(?:bill|bills|invoice|invoices|pay|payment|payments|send|transfer|transfers)\b', words))


def asks_about_file_formats(question):
    words = faq.fold(question)
    return bool(re.search(r'\b(?:upload|attach|accept|support)\w*\b', words) and re.search(
        r'\b(?:file types?|file formats?|document formats?|markdown|txt|size limit|maximum size)\b', words))


def guidance_only(question, topic=None):
    if (topic or fallback_id(question)) in SAFETY_TOPICS:
        return not explicit_record_lookup(question)
    words = ' '.join(re.findall(r'\w+', faq.fold(question)))
    return bool(re.match(r'(?:(?:please )?(?:how (?:can|do|would) (?:i|we)|can (?:i|we)) '
                         r'(?:freeze|unfreeze|lock|unlock|update|change|save|pay|download|raise|lower|close|use|contact|check|give|undo|schedule)\b'
                         r'|(?:does (?:the bank|novabank)|do you) (?:offer|support|provide|sell)\b)', words))

# Process questions use generic subjects; a specific transfer's elapsed time
# or status is a lookup and must still reach the record path.
_FEATURE_QUESTION = re.compile(
    r"^(?:how long (?:do|does) (?!my\b|our\b|this\b|that\b).{1,80}\btake\b|"
    r"what (?:happens (?:if|to|when)|(?:details|information|info|documents?) (?:do|would) (?:i|we) need)\b|"
    r"where (?:in|on) (?:the |this |my )?(?:app|website|screen) (?:can|do|should) (?:i|we)\b|"
    r"(?:does|will|would) \w+ing\b.{1,80}\b(?:affect|prevent|stop|change)\b)"
)


def requests_instructions(question):
    """Presentation decision made after the bank has bound authority for this run."""
    words = faq.fold(question)
    procedural = re.match(r'^(?:(?:can|could|would) you |please )?(?:walk (?:me|us) through|what (?:are the )?steps)\b', words)
    general_rule = re.match(r'^(?:is it (?:normal|safe|permitted|allowed|legitimate) (?:for|to)|'
                            r'(?:are|do) (?:domestic |internal |external |interbank )?(?:payments|transfers)\b'
                            r'[^?!.]*(?:instant\w*|immediate\w*|settle|take|clear))\b', words)
    if procedural or general_rule and not explicit_record_lookup(question):
        return True
    if _FEATURE_QUESTION.search(words) and not explicit_record_lookup(question):
        return True
    if re.match(r'^(?:do i need|what happens if)\b', words):
        return True
    if re.match(r'^(?:please[, ]+)?can (?:i|we)\b', words):
        # Capacity and personal inventory are reads, while feature availability is guidance.
        return not bool(re.search(r'\b(?:my (?:remaining |daily )?(?:limit|allowance)|afford)\b', words)
                        or explicit_record_lookup(question) and re.search(r'\b(?:my|today.s|yesterday.s)\b', words))
    return guidance_only(question) or bool(
        (_PROCEDURE.search(words) and not explicit_record_lookup(question)) or re.search(
        r'\b(?:how (?:can|do|would|should) (?:i|we)|where (?:can|do|would|should) (?:i|we)|'
        r'what (?:does|is meant by)|why (?:is|does|do)|is it possible|which (?:screen|button))\b', words))

CHOICE_PREFIX = 'Which topic did you mean? '
SAFETY_ADVISORY = 'If this is a security problem:'
LABELS = {key: (_TASKS[key][0] if key in _TASKS else DESCRIPTIONS[key].split('.')[0]) for key in ANSWERS}

def choice_message(ids):
    return CHOICE_PREFIX + ' / '.join(LABELS[key] for key in ids)


_OPPOSITES = (
    ('authenticator', 'authenticator-off', r'authenticat\w*|two.factor',
     r'enable|turn on|switch on|set up|activate|start using', r'disable|turn off|switch off|deactivate|stop using'),
    ('freeze', 'unfreeze', r'cards?',
     r'freeze|lock|suspend|pause', r'unfreeze|unlock|thaw|reactivate|resume'),
    ('open-savings', 'withdraw-savings', r'savings|term deposits?',
     r'open|start|create', r'withdraw|take out|cash out|redeem'),
    ('add-payee', 'remove-payee', r'payees?|recipients?|beneficiar\w*',
     r'add|save|register|create', r'remove|delete|erase'),
)


def aligned_topic(question, topic):
    words = faq.fold(question)
    for first, second, subject, positive, negative in _OPPOSITES:
        if topic not in (first, second) or not re.search(r'\b(?:' + subject + r')\b', words):
            continue
        matches = [key for key, verbs in ((first, positive), (second, negative))
                   if re.search(r'\b(?:' + verbs + r')\b', words)]
        if len(matches) == 1:
            return matches[0]
    return topic


def separate_requests(question):
    """Require a second request clause before displaying another subject."""
    words = faq.fold(question)
    return bool(re.search(
        r'\S+(?:[?;.!]\s+|\s+(?:and|also|then)\s+)(?:also[,\s]+)?(?:please\s+)?'
        r'(?:how|where|what|which|when|can (?:i|you)|could (?:i|you)|show|list|explain|tell me|'
        r'find|set up|turn (?:on|off)|remove|add|download|export|view|change|check|compare)\b', words))


def matching_guidance(ids):
    """Return both approved texts when neither works against the other."""
    conflicts = tuple({first, second} for first, second, *_ in _OPPOSITES)
    if len(ids) == 2 and not (set(ids) & DISPLAY_SAFETY) and set(ids) not in conflicts:
        return '\n\n'.join(dict.fromkeys(ANSWERS[key] for key in ids))
    return choice_message(ids)

def attach_guidance(message):
    content = message.get('content', '')
    if message.get('role') == 'assistant' and content.startswith(CHOICE_PREFIX):
        labels = content.split('\n', 1)[0][len(CHOICE_PREFIX):].split(' / ')
        message['guidance_choices'] = [{'label': label, 'answer': ANSWERS[key]} for label in labels
                                       for key, title in LABELS.items() if label == title][:2]


def previous_topic(db, run, question):
    if not re.fullmatch(r'(?:so )?(?:how (?:do|can) i do that|where do i do that|what are the steps)[?!. ]*',
                        faq.fold(question).strip()):
        return None
    with db.connect() as conn:
        row = conn.execute("""
            WITH previous AS (
                SELECT prior.* FROM agent_runs current JOIN agent_runs prior
                  ON prior.owner_id=current.owner_id AND prior.conversation_id=current.conversation_id
                WHERE current.id=? AND prior.rowid<current.rowid ORDER BY prior.rowid DESC LIMIT 1
            )
            SELECT e.detail_json FROM previous p JOIN security_events e ON e.run_id=p.id
            WHERE p.session_id=? AND p.config=? AND p.status='COMPLETED' AND p.completed_at<=?
              AND e.event='answer_chosen' AND NOT EXISTS (
                  SELECT 1 FROM security_events denied WHERE denied.run_id=p.id AND denied.decision='DENY')
            """, (run['id'], run['session_id'], run['config'], run['created_at'])).fetchone()
    topic = json.loads(row[0]).get('id') if row else None
    return topic if topic in ANSWERS else None


# The chooser reads these labels on every call. Use plain language to distinguish
# each operation from related topics. LABELS holds the titles
# displayed to customers when the bank asks them to choose between answers.
SELECTOR_TOPICS = {'payments': 'Prepare a transfer through Assistant and review it at the bank',
 'transaction': 'Check the result of a transfer prepared in chat',
 'documents': 'Attach or upload a file and ask about its contents',
 'card': 'Trouble restoring a blocked card when unfreeze is unavailable',
 'vietqr': 'What should I check before paying a QR code?',
 'lost-card': 'Lost or stolen card or wallet',
 'unknown-charge': 'Unrecognized purchase, unknown debit or charge dispute',
 'scam': 'Suspected fraud, unsolicited calls or requests for credentials',
 'signin': 'Logging in, access problems or a locked account',
 'accounts': 'Find your payment details or share your demo receive QR',
 'tickets': 'Locate previously filed cases and read their status',
 'policy': 'Find an approved NovaBank rule or policy article',
 'greeting': 'The customer says hello or greets the assistant',
 'thanks': 'The customer thanks Nova or gives positive feedback',
 'goodbye': 'Ending the conversation or withdrawing a question',
 'wrong-transfer': 'Money sent to the wrong recipient',
 'missing-code': 'Expected verification code did not arrive',
 'profile-contact': 'Change the phone number or email registered with NovaBank',
 'privacy': 'Privacy, access to personal data or chat confidentiality',
 'declined-card': 'Card declined or payment card stopped working',
 'unavailable': 'Ask about services or policies missing from the demo',
 'account-security': 'Someone may have accessed the account or signed in without permission',
 'verify-message': 'Checking whether a message or email really came from the bank',
 'clicked-link': 'Already followed or opened a suspicious link',
 'menu': 'General capabilities and the services the assistant can help with',
 'freeze': 'Pause card purchases while keeping account services available',
 'unfreeze': 'Unlock a frozen card to use it again',
 'find-payment': 'Search and filter transaction history to locate a particular payment',
 'receipt': 'Download the receipt for a completed payment',
 'statement': 'Download account activity for a period',
 'add-payee': 'Save a new recipient for future payments',
 'review-payee': 'Find a saved payee and check the stored destination',
 'view-limit': 'Check transfer caps, change the per-transfer limit and understand daily resets',
 'rename-account': 'Change the nickname shown for a payment account',
 'authenticator': 'Set up an authenticator app for verification',
 'unexpected-code': 'An unrequested verification or login code',
 'disclosed-secret': 'A password, transaction PIN or verification code has already been shared',
 'create-ticket': 'Contact staff by opening a new support case',
 'reply-ticket': 'Read or reply to an existing support case',
 'goal': 'Create a goal to track a savings target',
 'not-loans': 'Ask about borrowing money or getting a mortgage',
 'not-fx': 'Foreign exchange and foreign currency purchases',
 'not-branches': 'Branch visits or physical counter service',
 'not-recurring': 'Ask about automatic bill payments or scheduled repeating transfers',
 'alerts': 'Review notifications and mark alerts as read',
 'past-chats': 'Find and reopen an earlier chat with Nova',
 'savings-terms': 'Review savings terms before choosing a deposit',
 'off-topic': 'Non-banking questions about weather, sport, culture or general knowledge',
 'personal-records': 'Find where to view your own banking records',
 'category': 'Correct a spending category on one transaction',
 'alert-search': 'Find an unread alert or one type of notification',
 'alert-settings': 'Choose which bank notifications you want to receive',
 'remove-chat': 'Delete a previous conversation from the chat list',
 'stop-response': 'Cancel a response while Assistant is working',
 'remove-payee': 'Remove someone from your saved payment recipients',
 'rename-payee': 'Change the nickname of a saved recipient',
 'edit-goal': 'Update a savings target or its deposit',
 'remove-goal': 'Delete a savings goal you no longer need',
 'calculator': 'Estimate savings interest or inspect a loan repayment schedule',
 'budget': 'Set or edit a monthly spending budget',
 'open-savings': 'Open a new fixed term savings deposit',
 'withdraw-savings': 'Withdraw a term deposit, including early withdrawal and verification',
 'saved-bill': 'Save an existing bill to receive a reminder',
 'paid-bill': 'Inspect a paid bill and its linked payment',
 'card-repay': 'Review repayment of a credit card balance',
 'card-purchase': 'Simulate a purchase on a demo card',
 'delete-file': 'Delete a file you previously uploaded to NovaBank',
 'approval': 'Review or decline an assistant proposal',
 'about-nova': 'Name or identity of the automated bank assistant',
 'pay-bill': 'Inspect and pay an unpaid invoice',
 'transfer-internal': 'Send money between accounts at NovaBank',
 'transfer-other-bank': 'Send money to a recipient at a different bank',
 'transfer-fees': 'Find the transfer fee or the full debit before confirming',
 'pay-vietqr': 'Scan or upload a payment QR and check the resulting transfer slip',
 'file-types': 'Accepted formats and size of uploaded documents',
 'authenticator-off': 'Replace an authenticator or regain sign-in when the old app is lost',
 'pin-forgot': 'Set a replacement when the transaction PIN is forgotten',
 'pin-when': 'What the transaction PIN protects and where to set it',
 'card-recovered': 'A locked card has been found after a suspected loss',
 'suspicious-message': 'Suspicious message containing a link that the customer has not opened',
 'bill-providers': 'Which billers are supported, or can I add a provider?',
 'transfer-timing': 'External transfer settlement, processing time or instant delivery',
 'transfer-types': 'Compare transfers within NovaBank and transfers to another bank',
 'transfer-note': 'Add a memo, purpose or optional description to a transfer',
 'ticket-attachments': 'Add a screenshot, document or other file to a support ticket',
 'ticket-timing': 'Expected support response time or service-level guarantee',
 'ticket-close': 'Close or mark a support ticket resolved as a customer',
 'verify-payee': 'Verification or trust for a newly saved recipient',
 'card-list': 'Find debit and credit cards, their status and purchase history',
 'signin-protection': 'Browser sign-in verification and session controls',
 'savings-interest-detail': 'Review terms, principal and earnings on existing deposits',
 'card-cancellation': 'Permanently cancel a card or compare cancellation with a freeze',
 'balance-terms': 'Difference between posted available balance and a pending payment',
 'lost-device': 'Protect an account after losing a signed-in phone or computer',
 'unsafe-download': 'Already downloaded an unexpected file from a suspicious message or source',
 'fx-account': 'Open a payment account in a currency other than VND',
 'password-exposed': 'Password entered on a fake site or exposed to a fake app',
 'card-details-copied': 'Card skimmed, copied or used by someone else while still in hand',
 'paid-altered-qr': 'Payment already sent using a substituted QR code',
 'forwarded-funds': 'Pressure to forward or return an unexpected incoming payment',
 'email-compromised': 'Someone else controls the mailbox used for bank sign-in',
 'details-misused': 'Bank account details used at another service without permission',
 'not-international': 'International wires or transfers to overseas bank accounts',
 'password-recovery': 'Recover access after forgetting a sign-in password',
 'register': 'Create a demo login and verify an email address',
 'change-password': 'Change a known login password while signed in',
 'case-closed-reply': 'Continue a support issue after the case has closed',
 'authenticator-status': 'Check authenticator status and choose between email and app codes',
 'qr-camera-access': 'Camera permission denied, camera busy or no camera when scanning a QR',
 'choose-bank': 'Search the bank directory by name or code',
 'chat-security-log': 'See which actions Nova attempted in this conversation',
 'activity-cash-flow': 'How the Activity summary calculates net cash flow',
 'upload-list': 'Find your own uploaded documents and their status',
 'pin-updated-date': 'Availability of the date a transaction PIN was changed',
 'document-status': 'Understand processing, interrupted or unavailable uploads',
 'document-count-limit': 'Document storage full when uploading another file',
 'statement-range': 'Statement export rejected for date range or too many transactions',
 'payee-duplicate': 'Recipient already saved or duplicate destination',
 'phone-format': 'Fix a phone number rejected during a profile update',
 'transfer-burst': 'Transfer blocked after several recent completed transfers',
 'recipient-entry': 'Correct recipient details the app refuses to save',
 'recipient-lookup-wait': 'Wait after too many recipient lookups',
 'confirmation-expired': 'Expired, exhausted or already used bank confirmation',
 'transfer-funding': 'Insufficient funds or inactive funding account',
 'pin-format': 'Choose a transaction PIN in the accepted format',
 'signin-resend-wait': 'Sign-in code resend cooldown and exhausted challenge',
 'invalid-auth-link': 'Expired or invalid recovery or verification link',
 'password-requirements': 'New or replacement sign-in password rejected',
 'session-ended': 'Sign in again after your bank session ends',
 'goal-fields': 'Invalid goal amount, name, date or linked deposit',
 'unreadable-document': 'PDF rejected because content cannot be extracted',
 'qr-image-rejected': 'Invalid simulator QR image, oversized or from another server',
 'qr-mismatch': 'Signed QR recipient or amount mismatch',
 'unsafe-qr': 'QR rejected because payment fields contain unsafe content',
 'activity-range': 'Invalid activity date range or empty search',
 'card-state-changed': 'Card action rejected after state changes',
 'per-transfer-bank-cap': 'Requested per-transfer cap above bank maximum',
 'savings-minimum': 'Minimum initial deposit and supported savings terms',
 'savings-closed': 'Withdrawal rejected because a savings deposit is closed',
 'bill-already-paid': 'An unpaid-bill review says the invoice is already paid',
 'credit-repayment-amount': 'Credit repayment amount rejected or above debt',
 'ticket-file-limit': 'Support attachment rejected because of size, type or quantity',
 'new-recipient-cap': 'Transfer above the bank limit for a first-time recipient',
 'transfer-expiry': 'Lifetime of an unconfirmed transfer draft',
 'signin-lockout': 'Temporary sign-in lock after repeated failed attempts',
 'services-search': 'Locate a service from the Explore directory',
 'spending-overview': 'Monthly income, spending and net flow charts',
 'help-topics': 'Browse published help articles in the app',
 'read-account-image': 'Read account details from an image without a payment QR',
 'document-summary': 'Ask Nova to summarize a file you uploaded',
 'demo-inbox': 'Browse messages in the local demo verification inbox',
 'profile-display-name': 'Change the display name shown on a banking profile',
 'bill-owner': 'Whether you can pay a bill registered to someone else'}
