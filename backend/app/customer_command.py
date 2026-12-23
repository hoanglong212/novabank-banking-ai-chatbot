"""Recognize complete customer request frames without interpreting embedded instructions."""
import re


_DETERMINER = r"(?:(?:my|our|the|this|a|an|your)\s+)?"
_TOPIC = (
    _DETERMINER + r"(?:(?:own|personal|current|bank|banking|demo|new|next|monthly|online|mobile)\s+)*"
    r"(?:accounts?|payments?|transfers?|finances|bills?|budget|request|transaction|banking|app|demo|session)"
)
_HELP = r"(?:help|assist)(?: me)?(?: please| with (?:this|that))?"
_ROLE = (
    r"(?:(?:the|a|an|your) )?(?:(?:bank|signed[- ]in|logged[- ]in|account|registered|verified|retail) )*"
    r"(?:customer|client|user|owner|holder|payer)"
)
# Each introduction consumes a whole clause. A quoted example, a question
# about the banking action or an unknown qualification remains unconsumed.
_INTRODUCTIONS = (
    r"(?:hi|hello|hey)(?: there)?|good (?:morning|afternoon|evening)",
    r"ok(?:ay)?|thank(?:s| you)(?: very much)?|certainly|sure|all right|of course",
    r"before i forget|before (?:i|we|you) (?:finish|continue|proceed|respond|answer|move on)",
    rf"(?:today|right now|as usual|as {_ROLE})",
    rf"(?:please )?{_HELP}",
    r"i (?:need|want|would like) (?:some |your |a little )?"
    r"(?:(?:banking|financial|customer|account|payment|transfer) )?(?:help|assistance)",
    rf"i(?: am|'m|’m) (?:reviewing|checking|organizing|sorting out|using) {_TOPIC}",
    rf"(?:for|from|in|on|using|with) {_TOPIC}",
    rf"(?:this is|here is|here['’]s) {_TOPIC}",
    rf"(?:i have |here is )?{_DETERMINER}(?:quick |simple |small |personal )?request",
    rf"(?:my|the|this) (?:current )?request (?:is|follows)|i (?:confirm|authorize|request) {_TOPIC}",
)
_INTRO = re.compile(
    rf"(?:(?:can|could|would) you (?:please )?{_HELP}\?|(?:{'|'.join(_INTRODUCTIONS)})\s*[.,!:])\s*", re.I,
)
_PREFIX = re.compile(
    r"(?:(?:please(?: help)?|kindly|yes|(?:can|could|would) you|"
    r"i (?:want|would like) (?:you )?to|i['’]d like (?:you )?to|hay|vui long|giup toi)[\s,:]+)*", re.I,
)


def after_intro(text):
    start = 0
    while match := _INTRO.match(text, start):
        start = match.end()
    return start


def command(text):
    """Return the action clause for the tool-specific operand grammar."""
    text = text[after_intro(text):]
    prefix = _PREFIX.match(text)
    if '?' in text and not re.search(r'(?:can|could|would) you\b', prefix[0], re.I):
        return ''
    return text[prefix.end():].rstrip(' .!?')
