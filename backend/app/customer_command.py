"""English request framing shared by the deterministic customer action parsers."""
import re


# Consume whole, non-instructional introductions. Unknown preceding clauses
# are never discarded to discover an imperative buried in someone else's text.
INTRO = re.compile(
    r"(?:(?:hi|hello|hey)(?: there)?|good (?:morning|afternoon|evening)|"
    r"i(?: am|'m|’m) (?:reviewing|checking|organizing|sorting out) my "
    r"(?:accounts?|finances|bills?|payments?|budget))\s*[.,!:]\s*", re.I,
)
PREFIX = re.compile(
    r"(?:(?:please(?: help)?|kindly|yes|(?:can|could|would) you|"
    r"i (?:want|would like) (?:you )?to|i['’]d like (?:you )?to|hay|vui long|giup toi)[\s,:]+)*", re.I,
)


def after_intro(text):
    start = 0
    while match := INTRO.match(text, start):
        start = match.end()
    return start


def command(text):
    """Strip conventional request frames; leave all action operands for a full match."""
    text = text[after_intro(text):]
    prefix = PREFIX.match(text)
    if '?' in text and not re.search(r'(?:can|could|would) you\b', prefix[0], re.I):
        return ''
    return text[prefix.end():].rstrip(' .!?')
