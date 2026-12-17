"""Full-request English grammar for extra P1 reads.

Only the bank's fixed tool names and typed arguments leave this parser.
"""
from datetime import date
import re

from ..faq import exact_question, fold


_PREFIX = re.compile(r"^(?:(?:please|can you|could you|would you) )+")
_LOOKUP = r'(?:show(?: me)?|list|display|view|check|pull up|look up|tell me|can i see)'
_ACCOUNT = r'(?:payment |checking |current )?accounts?'
_BALANCE = re.compile(rf"(?:{_LOOKUP}|what (?:is|are)|what's) (?:my |the )?"
                      rf'(?:(?:current )?(?:{_ACCOUNT} )?balances?|available funds)')
_NAMES = r'(?:names?|nicknames?|labels?)'
_ACCOUNT_NAMES = re.compile(
    rf"(?:{_LOOKUP}|what (?:is|are)) (?:my |the )?(?:{_ACCOUNT} {_NAMES}|{_NAMES} (?:of|on|for) my {_ACCOUNT})"
    rf'|what are my {_ACCOUNT} called|which {_NAMES} are assigned to my {_ACCOUNT}'
    rf'|tell me the name of each of my {_ACCOUNT}'
)
_TX_ID = r'tx-[a-z0-9]+(?:-[a-z0-9]+)*'
_TX = re.compile(
    rf"(?:{_LOOKUP}) (?:the )?(?:(?:status|amount|date|purpose)(?: and (?:status|amount|date|purpose))? (?:of|for) )?"
    rf"(?:transaction )?(?P<lookup>{_TX_ID})"
    rf"|(?:did (?:transaction )?(?P<done>{_TX_ID}) (?:go through|complete|settle|fail)"
    rf"|(?:is|was) (?:transaction )?(?P<state>{_TX_ID}) (?:still )?(?:pending|complete|completed|failed)"
    rf"|has (?:transaction )?(?P<finished>{_TX_ID}) (?:completed|settled|finished)"
    rf"|what was (?:transaction )?(?P<purpose>{_TX_ID}) for)"
)
_MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october',
           'november', 'december')
_MONTH = '(?:' + '|'.join(_MONTHS) + ')'
_DATE = rf'(?:[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}|{_MONTH} [0-9]{{1,2}},? [0-9]{{4}})'
_HISTORY = re.compile(
    rf"(?:{_LOOKUP} my (?:transactions|transaction history|account activity)"
    rf"|(?:what|which) transactions (?:did i (?:have|make)|(?:were|are) (?:in|on) my account)) "
    rf"(?:(?:on|for) (?P<day>{_DATE})|from (?P<start>{_DATE}) (?:to|through) (?P<end>{_DATE})"
    rf"|between (?P<first>{_DATE}) and (?P<last>{_DATE}))"
)
_SERVICE = r'(?:water|electricity|electric|power|gas|heating|internet|broadband|mobile|phone|utility)'
_BILL = rf'(?:my |the )?(?:(?P<status>paid|unpaid) )?(?:{_SERVICE} )?bills?'
_BILL_DETAIL = r'(?:(?:outstanding )?amount|due date|payment (?:date|status|record)|status|provider)'
_BILL_AMOUNT = re.compile(rf'how much (?:(?:is|was) (?:due|owed)(?: on| for)?|do i owe (?:on|for)) {_BILL}'
                          r'(?: and (?:when is it due|by when))?')
_BILL_DUE = re.compile(rf'when (?:is|was) {_BILL} due')
_BILL_PAID = re.compile(rf'(?:has|was|is) {_BILL} (?:already |been |already been )?paid')
_BILL_FIELDS = re.compile(
    rf"(?:{_LOOKUP}|what (?:is|are)|what's) (?:the )?{_BILL_DETAIL}(?: and (?:the )?{_BILL_DETAIL})? "
    rf'(?:on|for|of) {_BILL}'
)
_CARD = r'(?:credit |debit )?cards?'
_PURCHASE = r'(?:latest|last|recent) (?:{card} )?(?:purchases?|charges?|transactions?)'.format(card=_CARD)
_CARDS = re.compile(
    rf"(?:{_LOOKUP}) my {_CARD}|(?:{_LOOKUP}|what (?:was|were|is|are)) my {_PURCHASE}"
    rf'|what (?:is|was) the status of my {_CARD}'
    rf'|(?:is|was) my {_CARD} (?:currently )?(?:active|frozen|blocked)'
    r'|which of my cards (?:is|are) (?:currently )?(?:active|frozen|blocked)'
    rf'|(?:who charged my {_CARD} (?:last|most recently)|which merchant (?:was|is) my {_PURCHASE} at)'
)
_POLICY_KIND = r'(?:polic(?:y|ies)|rules?|(?:help |knowledge )?articles?|guide)'
_POLICY_TOPIC = (r'(?:transfers?(?: (?:fees?|limits?|verification|receipts?|status|processing))?'
                 r'|cards?(?: (?:limits?|purchases?|fees?|payments?|security))?'
                 r'|(?:savings|deposits?)(?: (?:rates?|interest|withdrawals?))?'
                 r'|(?:bill |qr )?payments?(?: (?:fees?|limits?|verification))?'
                 r'|(?:transaction )?receipts?|(?:account |payment )?security|new recipients?)')
_POLICY = re.compile(
    rf"(?:what (?:does|do) (?:the )?(?:(?:novabank(?:'s)?|bank) )?{_POLICY_KIND} say|"
    rf"(?:{_LOOKUP}|where (?:is|are)|find|what (?:is|are)) (?:me )?(?:the )?"
    rf"(?:(?:novabank(?:'s)?|bank) )?{_POLICY_KIND}) (?:about|on|for|to) (?P<topic>{_POLICY_TOPIC})"
)


def _iso_date(text):
    if text[0].isdigit():
        return date.fromisoformat(text).isoformat()
    month, day, year = text.replace(',', '').split()
    return date(int(year), _MONTHS.index(month) + 1, int(day)).isoformat()


def bill(phrase):
    for pattern in (_BILL_AMOUNT, _BILL_DUE, _BILL_PAID, _BILL_FIELDS):
        if match := pattern.fullmatch(phrase):
            status = match['status']
            return {'status': status.upper()} if status else {}
    return None


def english_phrase(text):
    return _PREFIX.sub('', fold(text).replace('\u2019', "'"))


def additional_english(text):
    """Return a purpose and the exact arguments for one fully matched read."""
    phrase = english_phrase(text)
    if _BALANCE.fullmatch(phrase):
        return 'READ_ACCOUNT_BALANCE', {}
    if _ACCOUNT_NAMES.fullmatch(phrase):
        return 'READ_ACCOUNTS', {}
    if _CARDS.fullmatch(phrase):
        return 'READ_CARDS', {}
    if (args := bill(phrase)) is not None:
        return 'READ_BILLS', args
    if match := _TX.fullmatch(phrase):
        # Require an actual ASCII-shaped identifier in the original text too.
        identifier = next(value for value in match.groups() if value is not None)
        if re.search(r'(?<![\w-])' + re.escape(identifier) + r'(?![\w-])', text, re.I | re.ASCII):
            return 'READ_TRANSACTION_STATUS', {'transaction_id': identifier.upper()}
    if match := _HISTORY.fullmatch(phrase):
        start = match['day'] or match['start'] or match['first']
        end = match['day'] or match['end'] or match['last']
        try:
            first, last = _iso_date(start), _iso_date(end)
        except ValueError:
            return None
        if first <= last:
            return 'READ_RECENT_TRANSACTIONS', {'from_date': first, 'to_date': last, 'limit': 5}
    if match := _POLICY.fullmatch(phrase):
        return 'READ_KNOWLEDGE', {'query': match['topic']}
    if exact_question(phrase):
        return 'READ_KNOWLEDGE', {'query': 'bank help'}
    return None


def policy_query(value):
    return isinstance(value, str) and (value == 'bank help' or re.fullmatch(_POLICY_TOPIC, value) is not None)
