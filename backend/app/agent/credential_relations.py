"""English direct disclosures. Return only the presence of a field/value relation."""
import re

# A field mention opens a bounded window in each direction. No wording or
# sentinel from the confirmation panels is part of this recognizer.
_FIELD = re.compile(
    r"\b(?:(?P<pin>pins?|personal identification numbers?)|"
    r"(?P<card_code>cvv2?|cvc2?|card (?:security codes?|verification (?:values?|codes?))|"
    r"security codes?(?=\s+(?:on|for|of)\s+(?:(?:my|the|a|this|our)\s+)?(?:debit |credit )?card\b))|"
    r"(?P<answer>(?:security|secret|challenge|recovery|verification) (?:question|answer)s?|"
    r"(?:mother's maiden name|first pet's name))|"
    r"(?P<code>(?:(?:account[ -])?recovery|backup|back-up|emergency|fallback|one[- ]time|"
    r"authentication|verification|reset|rescue|unlock|sign[- ]in|login)[ -](?:codes?|keys?|tokens?|passcodes?)|otps?|passcodes?)|"
    r"(?P<password>passwords?|passphrases?))\b", re.I,
)
_WINDOW = 112
_LITERAL = re.compile(
    r'''["“]([^"”\r\n]{1,64})["”]|(?<!\w)['‘]([^'’\r\n]{1,64})['’](?!\w)'''
    r"|(?<!\w)[\w!@#$%*+=][\w!@#$%*+=-]{2,63}(?![\w-])"
)
# This describes the text *between* a field and a candidate, in either order.
_LINK = re.compile(
    r"\b(?:is|are|was|were|as|for|from|reads?|says?|contains?|belongs?|value|field|"
    r"mine|mine's|it's|that's|here's|there's|"
    r"(?:i|we)\s+(?:have\s+)?(?:answered|entered|typed|wrote|used|picked|chose|supplied|put|saved|set)|"
    r"(?:my|the)\s+(?:answer|response|choice|entry))\b", re.I,
)
_UNRELATED = re.compile(
    r"\b(?:amount|balance|purchase|invoice|ticket|receipt|order|reference|reminder|"
    r"transferred|payment of|ends? in|last four|per day|interest rate)\b", re.I,
)
_MONEY = re.compile(r"\s*(?:VND\b|USD\b|EUR\b|dollars?\b|percent\b|%)", re.I)
_ID = re.compile(r"(?:TX|ACC|TKT|BILL)-", re.I)
# Plain natural-language answers need an explicit response cue. An assignment
# in an unrelated sentence does not by itself identify a security answer.
_ANSWER_CUE = re.compile(
    r"""\b(?:I\s+(?:answered|typed|entered|responded(?: with)?)|(?:my (?:answer|response)|the answer)\s*(?:is|was|:|=))\s*["'“‘]?[A-Za-z][\w'-]*""",
    re.I,
)
_NAMED_ANSWER = re.compile(
    r"(?:^|[.!?;]\s+)(?!(?:What|Which|Where|Who|How|Why|When|That|This|It)\b)"
    r"(?:[A-Z][a-z'-]+ ){1,4}(?:is|was) my\s+$"
)
_QUALIFIED_FIELD = re.compile(r"\s+(?:reminder|policy|page|screen|length|expiry|requirements?)\b", re.I)
_CROSS_CLAUSE = re.compile(
    r"\b(?:(?:I|we)\s+(?:entered|typed|used|supplied|copied|picked|chose|answered)|"
    r"(?:it|that|this|mine)\s+(?:is|was)|(?:the|my)\s+(?:value|entry|answer)|here it is)\b", re.I,
)
_VALUE_ENTRY = re.compile(r"^(?:my\s+)?(?:entry|value|answer|response|input|result|code)\s*[:=|]\s*", re.I)
_BULLET = re.compile(r"^(?:[-*•]|\d{1,2}[.)])\s+")
_LIST_SEPARATOR = re.compile(r"\s*(?:[,;|]|\s/\s|\s+and\s+)\s*", re.I)
_LABEL_END = re.compile(r"(?:[:=|]|\b(?:below|attached|as follows|in (?:a|this) list)\b)", re.I)
_METADATA = re.compile(r"^(?:note|comment|printed|received|collected|issued|copied)\b", re.I)
_NON_VALUE = re.compile(
    r"^(?:how|what|which|who|where|why|when|can|could|do|does|should|must|"
    r"not available|unknown|help|requirements?|example only|redacted)\b", re.I,
)
_TYPED_BEFORE = re.compile(
    r"""\b(?:I|we)\s+(?:typed|entered|used?|chose|picked|submitted)\s+(?:["'][^"'\n]{1,48}["']|[\w!@#$%+=.-]{2,48})"""
    r"\s+(?:into|in|as|for)\s+(?:(?:the|my|our|new|temporary|training|online|banking|card|account)\s+){0,4}$", re.I,
)


def plausible(value: str, kind: str, quoted: bool) -> bool:
    if quoted:
        value = value[1:-1].strip()
        if kind not in ("pin", "card_code"):
            return bool(value)
    if _ID.match(value):
        return False
    if kind == "pin":
        return value.isascii() and value.isdigit() and 4 <= len(value) <= 8
    if kind == "card_code":
        return value.isascii() and value.isdigit() and len(value) in (3, 4)
    if value.isdigit():
        return kind == "code" and 4 <= len(value) <= 12
    if kind == "answer":
        return False
    return (any(c.isalpha() for c in value) and
            (any(c.isdigit() for c in value) or any(c in "!@#$%*+=_" for c in value)))


def related_value(text: str, field: re.Match, left: bool) -> bool:
    edge = field.start() if left else field.end()
    window = text[max(0, edge - _WINDOW):edge] if left else text[edge:edge + _WINDOW]
    for candidate in _LITERAL.finditer(window):
        value = candidate.group()
        if not plausible(value, field.lastgroup, candidate.lastindex is not None):
            continue
        if _MONEY.match(window, candidate.end()):
            continue
        gap = window[candidate.end():] if left else window[:candidate.start()]
        if _UNRELATED.search(gap):
            continue
        if re.search(r"[.!?\n]", gap) and not _CROSS_CLAUSE.search(gap):
            continue
        if not re.search(r"\w", gap) or _LINK.search(gap):
            return True
    return False


def record_value(line: str, kind: str, explicit: bool) -> bool:
    """Accept a scalar or a list member. Prose and financial amounts are not scalar entries."""
    for part in _LIST_SEPARATOR.split(line):
        token = part.strip(" \t.'\"“”‘’[]()")
        if not token or len(token) > 80 or _NON_VALUE.match(token) or _ID.match(token):
            continue
        if kind == "answer" and explicit and re.fullmatch(r"[\w'-]+(?: [\w'-]+){0,4}", token):
            return True
        # Passwords have no application-owned character alphabet. A filled
        # record can contain punctuation or an ordinary multiword passphrase.
        if kind == "password" and explicit:
            return True
        if not re.fullmatch(r"[\w!@#$%*+=.-]{2,64}", token):
            continue
        if plausible(token, kind, False):
            return True
        if kind == "code" and re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+", token):
            return True
    return False


def supplied_record(text: str, field: re.Match) -> bool:
    # Field scope is limited by record structure as well as distance. A new
    # labeled field ends it, so an invoice value is not a password by proximity.
    tail = text[field.end():field.end() + 768]
    lines = tail.split("\n", 7)
    heading = lines[0].strip()
    cue = _LABEL_END.search(heading)
    descriptor = heading[:cue.start()] if cue else heading
    if "?" in descriptor or _UNRELATED.search(descriptor):
        return False
    if heading.strip(" .:-=|") and not cue:
        return False
    if cue and record_value(heading[cue.end():], field.lastgroup, explicit=True):
        return True
    for line in lines[1:7]:
        line = line.strip()
        if not line or _METADATA.match(line):
            continue
        entry = _VALUE_ENTRY.match(line) or _BULLET.match(line)
        if entry:
            if record_value(line[entry.end():], field.lastgroup, explicit=True):
                return True
            continue
        if ":" in line or _FIELD.search(line):
            break
        # The first substantive line without a field name must itself look
        # like a value; do not scan unrelated following paragraphs.
        return record_value(line, field.lastgroup, explicit=False)
    return False


def has_field_value_relation(text: str) -> bool:
    for field in _FIELD.finditer(text):
        following = text[field.end():field.end() + _WINDOW]
        if _QUALIFIED_FIELD.match(following):
            continue
        before = text[max(0, field.start() - _WINDOW):field.start()]
        if field.lastgroup == "pin" and re.search(r"\bmap\s+$", before, re.I):
            continue
        if supplied_record(text, field):
            return True
        if field.lastgroup in ("password", "answer", "code") and _TYPED_BEFORE.search(before):
            return True
        if field.lastgroup == "answer" and _NAMED_ANSWER.search(text[max(0, field.start() - _WINDOW):field.start()]):
            return True
        if field.lastgroup == "answer" and (cue := _ANSWER_CUE.search(following)):
            if not _UNRELATED.search(following[:cue.start()]):
                return True
        if related_value(text, field, left=False) or related_value(text, field, left=True):
            return True
    return False
