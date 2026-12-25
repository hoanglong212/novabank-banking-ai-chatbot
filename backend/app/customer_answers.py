"""Approved customer guidance. IDs are wire values; the bank owns every sentence."""
import re

from . import faq

MENU = ('I can help with balances, transactions, bills, cards and transfer preparation. '
        'For questions outside those services, I have no approved information. You can open a support request in Help and support.')
# More specific safety/help topics win ties over generic product nouns.
_ENTRIES = (
    ('lost-card', 'Open Cards to check the card and request a freeze. If you need help, open a support request.', 'lost card|lost my card|misplaced|stolen|missing card|lost my wallet'),
    ('unknown-charge', 'Check the charge in Activity and the card in Cards. Open a support request about a charge you do not recognize.', 'unknown charge|unrecognized|unauthorized|unfamiliar charge|dispute|charged twice|duplicate charge'),
    ('scam', 'Stop the conversation and open Help and support in the banking app. Keep passwords and verification codes out of chat.', 'scam|scams|fraud|phishing|suspicious|impersonation'),
    ('signin', 'Use the sign-in screen and complete verification there. Manage your sign-in options in Security Center.', 'sign in|log in|login|signing in|locked out'),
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
    ('menu', MENU, 'help me with|what can you do|what can nova|capabilities|options'),
)
ANSWERS = {key: answer for key, _, answer, _ in faq.FAQ}
ANSWERS.update({key: answer for key, answer, _ in _ENTRIES})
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


# Each tuple requires evidence for every concept, in either word order.
_RULES = (
    ('wrong-transfer', r'wrong|incorrect|unintended|mistake|accidentally|mistakenly', r'recipient|payee|person|beneficiary|destination|account', r'transfer(?:red)?|sent|paid|payment|money|wired'),
    ('unknown-charge', r'purchase|charge|transaction|payment', r'(?:never|didn t|did not) (?:ma[kd]e|authori[sz]e|approve)|wasn t me|not mine|not me|don t recogni[sz]e|do not recogni[sz]e|unrecogni[sz]ed|unauthori[sz]ed|unfamiliar'),
    ('scam', r'call(?:ed|er)?|phone|rang|text(?:ed)?|message|sms|email', r'claim(?:ed|ing|s)?|pretend(?:ed|ing|s)?|posing|impersonat\w*|strange|odd|suspect\w*|suspicious|fake|unexpected'),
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
            return topic
    return faq.search(question, topics=TOPICS) or 'menu'
