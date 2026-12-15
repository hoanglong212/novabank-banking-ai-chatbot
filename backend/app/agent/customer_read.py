"""Choose a planner lookup for ordinary English questions about bank records."""
import re

from ..banking_workflow import affirmative_action
from ..faq import fold


PERSONAL = re.compile(r"\b(?:my|mine|i|me)\b")
DOCUMENT = re.compile(r'\b(?:document|documents|uploaded|pdf|file|attachment|contract)\b')
BILL = re.compile(r'\b(?:bills?|invoices?)\b')
BILL_SERVICE = re.compile(r'\b(?:water|electric(?:ity)?|power|gas|heating|internet|broadband|phone|mobile|utility)\b')
CARD = re.compile(r'\bcards?\b')
RECENT_CARD_ACTIVITY = re.compile(r'\b(?:last|latest|recent)\b.{0,40}\b(?:purchases?|charges?|transactions?)\b')
ACCOUNT = re.compile(r'\baccounts?\b')
ACCOUNT_NAME = re.compile(r'\b(?:names?|named|nicknames?|labels?|called)\b')
POLICY = re.compile(r'\b(?:polic(?:y|ies)|rules?|(?:help |knowledge )?articles?|guide|recommend)\b')
TRANSACTIONS = re.compile(r'\b(?:transactions?|transfers?|payments?|debits?|credits?|bank activity)\b')
PAST_PAYMENT = re.compile(r'\b(?:did i(?: (?:already|ever|just))? (?:pay|send)'
                          r'|i(?: (?:have|already|just|previously)){0,2} (?:paid|sent))\b')
MULTI_TASK = re.compile(r'\b(?:if|unless|then)\b|[\r\n;]|[.!?]\s+\S|'
                        r'\band (?:please )?(?:pay|send|transfer|close|freeze|lock|create|open|change|update|remove)\b')
ACTIONS = r'pay|send|transfer|close|freeze|lock|create|open|change|update|remove|cancel'


def route(text):
    """Return a planner hint only. The bank gateway still validates every call."""
    question = fold(text.strip())
    if DOCUMENT.search(question) or MULTI_TASK.search(question) or affirmative_action(question, ACTIONS):
        return None
    if POLICY.search(question) and re.search(r'\b(?:bank|novabank|banking|cards?|transfer|deposits?|savings?|qr|payment)\b', question):
        return 'search_knowledge'
    if BILL.search(question) and (BILL_SERVICE.search(question) or PERSONAL.search(question)):
        return 'get_bills'
    personal = PERSONAL.search(question)
    if CARD.search(question) and (personal or RECENT_CARD_ACTIVITY.search(question)):
        if ACCOUNT.search(question) and re.search(r'\b(?:payment|checking|current) account balance\b', question):
            return None
        return 'get_cards'
    if not personal:
        return None
    if ACCOUNT.search(question) and ACCOUNT_NAME.search(question):
        return 'get_accounts'
    if (TRANSACTIONS.search(question) or PAST_PAYMENT.search(question)
            or re.search(r'\b(?:came out of|went into)\b', question)):
        return 'get_recent_transactions'
    return None
