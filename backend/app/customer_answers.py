"""Approved customer guidance. IDs are wire values; the bank owns every sentence."""
from . import faq

MENU = 'I can help you check balances, find transactions, review bills and cards, or prepare a transfer. You can also open a support request.'
# More specific safety/help topics win ties over generic product nouns.
_ENTRIES = (
    ('lost-card', 'Open Cards to check the card and request a freeze. If you need help, open a support request.', 'lost card|lost my card|misplaced|stolen|missing card|lost my wallet'),
    ('unknown-charge', 'Check the charge in Activity and the card in Cards. Open a support request about a charge you do not recognize.', 'unknown charge|unrecognized|unauthorized|unfamiliar charge|dispute|charged twice|duplicate charge'),
    ('scam', 'Stop the conversation and open Help and support in the banking app. Keep passwords and verification codes out of chat.', 'scam|scams|fraud|phishing|suspicious|impersonation'),
    ('signin', 'Use the sign-in screen and complete verification there. Manage your sign-in options in Security Center.', 'sign in|log in|login|signing in|locked out'),
    ('bills', 'Open Bills to check the provider, amount, due date and payment status. You can ask Nova to prepare an unpaid bill for review.', 'bill|bills|invoice|invoices|utility payment|due date'),
    ('cards', 'Open Cards to see your cards, their status and recent purchases. Check the card details before requesting a change.', 'cards|card details|card status|debit card|credit card|card purchases'),
    ('limits', 'Check the per-transfer limit in the banking app. You can ask Nova to prepare a limit change for your review.', 'limit|limits|transfer cap|ceiling'),
    ('payees', 'Open your saved recipients to review a payee. Verify the destination account and bank before confirming a transfer.', 'payee|payees|beneficiary|beneficiaries|saved recipient|saved recipients'),
    ('accounts', 'Check your payment accounts on the dashboard. Ask Nova for a current balance or your account labels.', 'balance|balances|account labels|account nickname|my accounts'),
    ('savings', 'Open Savings to review your deposits. You can ask about your active savings principal or interest.', 'savings|interest|deposit balance'),
    ('tickets', 'Open Help and support to create a request or check a ticket and its replies.', 'ticket|tickets|track a request|file a complaint'),
    ('policy', 'Ask for a NovaBank policy by topic. Nova can look up published guidance and show its source.', 'policy|policies|rules|bank article|bank articles'),
    ('greeting', 'Welcome. How can I help you today?', 'hi|hello|hey|good morning|good afternoon|xin chao'),
    ('thanks', 'You’re welcome. You can ask another banking question here.', 'thanks|thank you|cam on'),
    ('goodbye', 'Goodbye. You can return to Assistant when you need help with your banking.', 'goodbye|bye|see you|tam biet'),
    ('menu', MENU, 'help me with|what can you do|what can nova|capabilities|options'),
)
ANSWERS = {key: answer for key, _, answer, _ in faq.FAQ}
ANSWERS.update({key: answer for key, answer, _ in _ENTRIES})
TOPICS = {key: phrases.split('|') for key, _, phrases in _ENTRIES}
TOPICS.update({key: [faq.fold(p) for p in phrases] for key, _, _, phrases in faq.FAQ})
TOPICS['payments'] += ['transfer', 'transfers', 'send money', 'chuyen tien']
TOPICS['card'] += ['card is blocked', 'card is frozen']
TOPICS['transaction'] += ['activity', 'transaction', 'transactions', 'payment history']
TOPICS['qr-demo'] += ['qr', 'qr code']
TOPICS['documents'] += ['upload', 'document', 'attachment']
TOPICS['security'] += ['password', 'verification codes', 'codes']
TOPICS['support'] += ['support', 'help desk']
SELECTORS = {'ANSWER:' + key: answer for key, answer in ANSWERS.items()}


def fallback_id(question):
    return faq.exact_question(question) or faq.search(question, topics=TOPICS) or 'menu'
