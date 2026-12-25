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
    ('account-security', 'Open Profile, Security Center and review your sessions and sign-in history. If you see access you do not recognize, open a support request in the app.', ''),
    ('verify-message', 'Open the NovaBank app yourself and use Help and support to check the message. Keep passwords and verification codes out of replies.', ''),
    ('clicked-link', 'Close the page. Open the NovaBank app yourself, review Activity and your sessions in Security Center, and report what happened through Help and support. Keep passwords and codes out of the report.', ''),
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


# Wire descriptions are authored by the bank and never derived from a search result.
DESCRIPTIONS = {key: title for key, title, _, _ in faq.FAQ}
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
    'menu': 'What the assistant does, its identity or general capabilities.',
})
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


def immediate_id(question, fallback):
    if fallback in SAFETY_TOPICS:
        return fallback
    words = ' '.join(re.findall(r'\w+', faq.fold(question)))
    for topic in ('greeting', 'thanks', 'goodbye'):
        if words in TOPICS[topic]:
            return topic
    return None


# A record noun in a report is insufficient. Require a request addressed to the bank
# with a record as its object.
_RECORD = (r'(?:accounts?|balances?|transactions?|transfers?|purchases?|charges?|payments?|activity|history|'
           r'records?|bills?|cards?|payees?|recipients?|deposits?|spending|savings|limits?|tickets?|status)\b')
# Modifiers such as a date or a count can precede the record. An embedded
# how-to or purpose clause is not the direct object of the lookup.
_RECORD_OBJECT = r'(?:me\s+)?(?:(?!(?:how|why|what|if|whether|to|for|about|with|should)\b)\w+\s+){0,6}' + _RECORD
_LOOKUP = re.compile(r'(?:^|[.!?,;:]|\band\b)\s*(?:(?:can|could|would|will) you\s+)?(?:please\s+)?'
                     r'(?:(?:show|list|display|look up|pull up|check|review|i want to see|what (?:is|are)|which)\s+'
                     + _RECORD_OBJECT + r'|(?:how much|when (?:was|is|did))\b[^.!?,;:]*?\b' + _RECORD + r')')


def guidance_only(question, topic=None):
    if (topic or fallback_id(question)) in SAFETY_TOPICS:
        return not _LOOKUP.search(faq.fold(question))
    words = ' '.join(re.findall(r'\w+', faq.fold(question)))
    return bool(re.match(r'(?:(?:please )?(?:how (?:can|do|would) (?:i|we)|can (?:i|we)) '
                         r'(?:freeze|unfreeze|lock|unlock|update|change|save|pay|download|raise|lower|close|use|contact|check|give|undo|schedule)\b'
                         r'|(?:does (?:the bank|novabank)|do you) (?:offer|support|provide|sell)\b)', words))
