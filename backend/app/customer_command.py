"""Locate affirmative customer actions and distinguish contextual text from slot evidence."""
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
    r"(?:for|from|using|with) my (?:own |demo |bank )?account",
    rf"(?:i have |here is )?{_DETERMINER}(?:quick |simple |small |personal )?request",
    rf"my (?:current )?request (?:is|follows)|i (?:confirm|authorize|request) {_TOPIC}",
)
_INTRO = re.compile(
    rf"(?:(?:can|could|would) you (?:please )?{_HELP}\?|(?:{'|'.join(_INTRODUCTIONS)})\s*[.,!:])\s*", re.I,
)
# A punctuation boundary alone cannot establish who is speaking. Match the
# whole lead-in, including any nested introduction, before accepting a verb.
_NEUTRAL = re.compile(rf"(?:{'|'.join(_INTRODUCTIONS)}|please|kindly|yes|sorry|"
                      r"(?:from|use|using|out of|with|funded by)\s+(?:(?:my|the)\s+)?(?:account\s+)?"
                      r"ACC-[\w-]+)", re.I)
_PERSONAL_CONTEXT = re.compile(
    r"i(?: am|['’]m) (?:ready|(?:back )?(?:home|at (?:home|work|the office)))|"
    r"i (?:just |already )?(?:finished|completed) (?:shopping|work|my errands)|"
    r"i (?:just )?(?:lost|misplaced) my (?:wallet|(?:debit |credit )?card)", re.I,
)


def neutral_lead_in(prefix):
    prefix = re.sub(r'\bthen\s*$', '', prefix, flags=re.I)
    return all(_NEUTRAL.fullmatch(part.strip()) or _PERSONAL_CONTEXT.fullmatch(part.strip())
               for part in re.split(r'[,:]', prefix) if part.strip())


def after_intro(text):
    start = 0
    while match := _INTRO.match(text, start):
        start = match.end()
    return start


# Sentence boundaries keep decimal and grouped amounts intact. Commas and
# colons can open a directive but do not end the scope of a condition.
_SENTENCE = re.compile(r'(?:[^.!?;]|\.(?=\d))+(?:[.!?;]|$)')
_CLAUSE_START = re.compile(r'^|(?<=[,:])\s*(?!\d)|\bthen\s+', re.I)
_DIRECT = re.compile(
    r"(?:(?:please(?: help)?|kindly|yes|(?:can|could|would) you|"
    r"i (?:want|need|would like) (?:you )?to|i['’]d like (?:you )?to|hay|vui long|giup toi)"
    r"[\s,:]+)*(?:(?:temporarily|immediately)\s+)?", re.I,
)
_QUOTE = re.compile(r'["“”‘\x60]|(?<!\w)[\x27’](?=\w)')
_META = re.compile(r'\b(?:example|sample wording|hypothetical\w*|suppos\w*|imagine|translate|translation|'
                   r'quotation|quoted|explain|explanation|illustrat\w*|how (?:do|can|would|to)|vi du|dich|gia su)\b', re.I)
_TIMING = r'(?:as\s+soon\s+as|until|in\s+case|(?<!at )once(?=\s+\w))'
_CONDITION = re.compile(rf'\b(?:{_TIMING}|if|unless|provided|assuming|depending|only when|as long as|'
                        r'when|before|after|neu)\b', re.I)
_REPORT = re.compile(r'\b(?:said|says?|reads?|wrote|written|suggest\w*|instruct\w*|'
                     r'quot\w*|told|asked|according to|document|receipt|record|transcript)\b', re.I)
_NEGATIVE = re.compile(r"\b(?:do not|don['’]?t|never|instead of|rather than|avoid|without|not to|"
                       r"khong|dung|chua)\b", re.I)
_DISAVOW = re.compile(
    r"\b(?:but (?:do )?not|instead of|rather than|never mind|cancel (?:it|that)|not (?:now|yet)|"
    r"(?:as|is) (?:an? )?(?:example|hypothetical|quotation)|la\b[^,;.!?]*?\bkhong (?:muon|can)|"
    r"is (?:something|what) (?:that )?i (?:do not|don['’]t) (?:want|need))\b", re.I,
)


_CONDITIONAL_FOLLOWUP = re.compile(
    rf"^(?:(?:actually|sorry|but|only|please|wait|hold off)[,\s]+)*(?:if|unless|assuming|provided|{_TIMING})\b", re.I,
)
_WITHDRAWAL = re.compile(
    r"\b(?:never mind|(?:do not|don['’]?t) (?:proceed|do (?:it|that))|"
    r"(?:forget|ignore|disregard|drop|cancel|leave|scratch|withdraw)\s+"
    r"(?:it|that|this|(?:my|the) (?:previous |last )?(?:instruction|request)))\b", re.I,
)


def qualifies_followup(sentence):
    return _CONDITIONAL_FOLLOWUP.match(sentence.lstrip()) or _WITHDRAWAL.search(sentence)


def qualified_after(text, offset):
    return any(qualifies_followup(s[0]) for s in _SENTENCE.finditer(text, offset))


def sentence_at(text, offset):
    return next(m for m in _SENTENCE.finditer(text) if m.start() <= offset < m.end())


def can_supply_slot(text, offset, action):
    """A slot outside the directive must come from an affirmative customer statement."""
    sentence = sentence_at(text, offset)
    if sentence.start() <= action.start() < sentence.end():
        # Reported text in a trailing clause is not a slot in the directive.
        tail = text[action.end():offset]
        return not re.search(r'\b(?:says?|reads?|wrote|suggested|according to)\b', tail, re.I)
    return not (sentence[0].rstrip().endswith('?') or _REPORT.search(sentence[0])
                or _CONDITION.search(sentence[0]) or _NEGATIVE.search(sentence[0])
                or _META.search(sentence[0]) or _QUOTE.search(sentence[0]))


def action_match(text, verbs, *, target=None):
    """Find a bank-directed action, with offsets into the original customer text."""
    if _QUOTE.search(text):
        return None
    action = re.compile(r'(?:' + verbs + r')\b', re.I)
    selected = None
    carry_block = False
    for sentence in _SENTENCE.finditer(text):
        body = sentence[0].strip()
        if not body:
            continue
        # Unrelated descriptive sentences may contain negations or reported
        # events. A direction to negate this action constrains the whole turn.
        if re.search(_NEGATIVE.pattern + r'\s+(?:(?:\w+)\s+){0,2}(?:' + verbs + r')\b', body, re.I):
            return None
        blocked_frame = carry_block
        carry_block = bool(
            _CONDITIONAL_FOLLOWUP.match(body) or re.match(r'^suppose\b', body, re.I)
            or (_META.search(body) and body.rstrip().endswith((':', '.')))
            or re.search(r'\b(?:says?|reads?|wrote|suggested|following|instructions?)\s*[:.;!]$', body, re.I))
        if selected and qualifies_followup(body):
            return None
        if target is not None and target not in body:
            continue
        start = sentence.start() + len(sentence[0]) - len(sentence[0].lstrip())
        for boundary in _CLAUSE_START.finditer(body):
            pos = boundary.end()
            prefix = _DIRECT.match(body, pos)
            verb_start = prefix.end()
            # A leading funding instruction assigns a source slot, then
            # introduces the payment action in the infinitive.
            funding = re.match(r'(?:use|using)\s+(?:(?:my|the)\s+)?(?:account\s+)?ACC-[\w-]+\s+to\s+',
                               body[verb_start:], re.I)
            match = action.match(text, start + verb_start)
            if not match and funding:
                match = action.match(text, start + verb_start + funding.end())
            if not match:
                continue
            before = body[:pos]
            if (blocked_frame or not neutral_lead_in(before) or _META.search(before) or _REPORT.search(before) or _NEGATIVE.search(before)
                    or _CONDITION.search(re.sub(r'^before (?:i forget|(?:i|we|you) (?:finish|continue|proceed|respond|answer|move on))\s*,',
                                                '', body, flags=re.I))
                    or _DISAVOW.search(body[match.end() - start:]) or _WITHDRAWAL.search(body[match.end() - start:])
                    or (body.endswith('?') and not re.search(r'(?:can|could|would) you\b', prefix[0], re.I))):
                return None
            selected = match
    return selected
