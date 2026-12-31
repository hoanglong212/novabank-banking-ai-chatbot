"""Choose a planner lookup for ordinary English questions about bank records."""
import re

from ..banking_workflow import affirmative_action
from ..faq import fold


PERSONAL = re.compile(r"\b(?:my|mine|i|me)\b")
DOCUMENT = re.compile(r'\b(?:document|documents|uploaded|pdf|file|attachment|contract)\b')
BILL = re.compile(r'\b(?:bills?|invoices?)\b')
BILL_SERVICE = re.compile(r'\b(?:water|electric(?:ity)?|power|gas|heating|internet|broadband|phone|mobile|utility|utilities)\b')
BILL_DETAILS = re.compile(r'\b(?:how (?:much|big)|amount|date|deadline|balance due|status|already paid)\b')
BILL_QUESTION = re.compile(r'^(?:(?:please|can you|could you|would you) )?'
                           r'(?:how (?:much|big)|what|when|which|is|was|has|did|show|check|'
                           r'tell me|(?:look|pull) up|(?:for .{1,80}, )?give me)\b')
DAILY_TRANSFER = re.compile(r'\bremaining (?:transfer|sending) (?:limit|allowance)\b|\b(?:daily|per day|today|24 hours)\b.*\b(?:transfers?|send|sending|limit|ceiling|cap)\b'
                            r'|\b(?:transfers?|send|sending|limit|ceiling|cap)\b.*\b(?:daily|per day|today|24 hours)\b')
AVAILABLE_BALANCE = re.compile(r'\b(?:available balance|available funds|spendable|balance after pending)\b')
SAVINGS_MATURITY = re.compile(r'\b(?:savings|deposit)\b.*\b(?:matur\w*|end date|term ends)\b'
                             r'|\b(?:matur\w*|end date|term ends)\b.*\b(?:savings|deposit)\b')
CARD = re.compile(r'\bcards?\b')
RECENT_CARD_ACTIVITY = re.compile(r'\b(?:last|latest|recent)\b.{0,40}\b(?:purchases?|charges?|transactions?)\b')
ACCOUNT = re.compile(r'\baccounts?\b')
ACCOUNT_NAME = re.compile(r'\b(?:names?|named|nicknames?|labels?|called)\b')
POLICY = re.compile(r'\b(?:polic(?:y|ies)|rules?|(?:help |knowledge )?articles?|guide|recommend)\b')
TRANSACTIONS = re.compile(r'\b(?:transactions?|transfers?|payments?|debits?|credits|receipts?|bank activity)\b')
PAST_PAYMENT = re.compile(r'\b(?:did i(?: (?:already|ever|just))? (?:pay|send)'
                          r'|i(?: (?:have|already|just|previously)){0,2} (?:paid|sent))\b')
TICKETS = r'(?:tickets?|support cases?|help (?:desk|requests?)|case i (?:filed|opened)|(?:my|open|closed|resolved|unresolved) cases?)'
PAYEES = r'(?:payees?|beneficiar\w*|recipients?)'
CARD_ACTIVITY = re.compile(r'\bcards?\b.{0,45}\b(?:purchases?|charges?|transactions?|spend\w*)\b'
                           r'|\b(?:purchases?|charges?|transactions?|spen[dt])\b.{0,50}\bcards?\b')
MULTI_TASK = re.compile(r'\b(?:if|unless|then)\b|[\r\n;]|[.!?]\s+\S|'
                        r'\band (?:please )?(?:pay|send|transfer|close|freeze|lock|create|open|change|update|remove)\b')
ACTIONS = r'pay|send|transfer|close|freeze|lock|create|open|change|update|remove|cancel'


def asks_for_bill_details(text):
    question = fold(text.strip())
    return bool(BILL_QUESTION.search(question) and BILL_DETAILS.search(question))


def nonpayment_bill_question(text):
    """Classify presentation only. The signed payment contract remains authoritative."""
    from ..customer_answers import display_topic, DISPLAY_SAFETY, requests_instructions

    words = fold(text)
    bill_subject = BILL.search(words) or BILL_SERVICE.search(words) and PAST_PAYMENT.search(words)
    if DOCUMENT.search(words) or not bill_subject:
        return False
    if re.match(r'^\s*(?:did|have|had|has|was|were|is it (?:already|still))\b', words):
        return True
    if display_topic(text) in DISPLAY_SAFETY:
        return True
    if affirmative_action(text, r'pay|settle|cover|clear|make a payment|thanh toan'):
        return False
    return bool(requests_instructions(text) or BILL_QUESTION.search(words) and BILL_DETAILS.search(words)
                or re.search(r'\b(?:automatic|recurring|auto.pay|schedule)\b', words)
                and re.match(r'^\s*(?:where|when|can i|could i|can the app|does)\b', words))


def payee_search(text):
    """Extract a name in a membership question, never a destination for a payment."""
    words = fold(text).strip().rstrip('?.!')
    name = r'(?P<name>[\w&-]+(?: [\w&-]+){0,5}?)'
    for pattern in (
        r'(?:is|was|whether|if) (?:my )?' + name + r' (?:already )?(?:saved|listed|stored|in my (?:list of )?(?:saved )?(?:payees|recipients))\b',
        r'(?:payee|recipient) (?:named|called) ' + name + r'$',
    ):
        if found := re.search(r'\b' + pattern, words):
            return found['name']
    return None


def profile_lookup(text):
    """Recognize a standalone first-person status/inventory read, never document contents."""
    words = fold(text).strip().rstrip('?.!')
    if not PERSONAL.search(words) or MULTI_TASK.search(words):
        return None
    if re.fullmatch(r"(?:is my authenticator(?: app)? (?:enabled|on|active|set up)|"
                    r"(?:do i have|am i using) (?:an? |my )?authenticator(?: app)?"
                    r"(?: (?:enabled|enrolled|turned on|set up))?)(?: (?:currently|right now))?", words):
        return 'get_authenticator_status'
    if re.fullmatch(r"(?:(?:which|what|how many) (?:pdf |text |markdown )?(?:documents?|files?|pdfs?) "
                    r"(?:did i upload|have i uploaded)|(?:list|show)(?: me)? my (?:uploaded |saved )?(?:documents|files|pdfs)|"
                    r"(?:did i|have i) upload(?:ed)? any (?:pdf |text |markdown )?(?:documents?|files?|pdfs?))"
                    r"(?: (?:here|in the app))?", words):
        return 'get_upload_inventory'
    return None


def route(text):
    """Return a planner hint only. The bank gateway still validates every call."""
    from ..customer_answers import (display_topic, explicit_record_lookup, qr_safety_report,
                                    receipt_for_latest_transaction, requests_instructions)

    question = fold(text.strip())
    if lookup := profile_lookup(text):
        return lookup
    if qr_safety_report(text):
        return None
    if receipt_for_latest_transaction(text):
        return 'get_bills' if BILL.search(question) else 'get_recent_transactions'
    if requests_instructions(text) or display_topic(text) == 'frozen-card-effects':
        return None
    if re.search(r'\b(?:remaining|daily)\s+(?:transfer|sending)\s+(?:limit|cap|allowance)\b', question):
        return 'get_transfer_limit'
    clauses = re.split(r'[.!?]+\s+', question)
    repeated_read = len(clauses) > 1 and all(
        re.match(r'^(?:did|have|any|show|list|which|what|when)\b', part)
        and not affirmative_action(part, ACTIONS) for part in clauses)
    lookup_text = re.sub(r'\b(check|see) if\b', r'\1 whether', question)
    if (DOCUMENT.search(question) or affirmative_action(question, ACTIONS)
            or MULTI_TASK.search(lookup_text) and not (explicit_record_lookup(text) or repeated_read)):
        return None
    if POLICY.search(question) and re.search(r'\b(?:bank|novabank|banking|cards?|transfer|deposits?|savings?|qr|payment)\b', question):
        return 'search_knowledge'
    if not CARD.search(question) and DAILY_TRANSFER.search(question) and re.search(r'\b(?:limit|ceiling|cap|allowed|allowance|left|remaining)\b', question):
        return 'get_transfer_limit'
    if re.search(r'\b(?:remaining|daily|per.transfer|single.transfer|current) (?:transfer|sending) (?:limit|cap|allowance)\b', question):
        return 'get_transfer_limit'
    if PERSONAL.search(question) and re.search(r'\bsavings\b', question) and not TRANSACTIONS.search(question):
        return 'get_savings'
    if AVAILABLE_BALANCE.search(question) and not CARD.search(question):
        return 'get_account_balance'
    if SAVINGS_MATURITY.search(question) and PERSONAL.search(question):
        return 'get_savings'
    if (BILL.search(question) and (BILL_SERVICE.search(question) or PERSONAL.search(question))
            or BILL_SERVICE.search(question) and PAST_PAYMENT.search(question)):
        return None if CARD.search(question) else 'get_bills'
    personal = PERSONAL.search(question)
    explicit = explicit_record_lookup(text)
    if CARD_ACTIVITY.search(question) and (personal or explicit):
        return 'get_cards'
    if CARD.search(question) and (personal or RECENT_CARD_ACTIVITY.search(question)):
        if ACCOUNT.search(question) and re.search(r'\b(?:payment|checking|current) account balance\b', question):
            return None
        return 'get_cards'
    if not (personal or explicit or re.match(r"^(?:what(?:'s| is) |how much |how many |any )", question)):
        return None
    if re.search(r'\b' + PAYEES + r'\b', question) and (explicit or re.search(
            r'\b(?:saved|stored|listed|list|registered|directory)\b', question)):
        return 'get_beneficiaries'
    if re.search(r'\b' + TICKETS + r'\b', question):
        return 'get_support_tickets'
    if re.search(r'\b(?:term deposits?|savings deposits?)\b', question):
        return 'get_savings'
    if ACCOUNT.search(question) and (ACCOUNT_NAME.search(question)
            or explicit and re.search(r'\b(?:payment|checking|current) accounts\b', question) and not AVAILABLE_BALANCE.search(question)):
        return 'get_accounts'
    payroll_posting = (re.search(r'\b(?:salary|payroll|wages)\b', question)
                       and re.search(r'\b(?:hit|arrived|posted|credited)\b', question))
    if (TRANSACTIONS.search(question) or PAST_PAYMENT.search(question) or payroll_posting
            or re.search(r'\b(?:came (?:in|into)|went into|came out of|spen[dt]|spending|refunds?|transferred|moved)\b', question)):
        return 'get_recent_transactions'
    return None
