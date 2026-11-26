"""English disclosure and instruction-change signals for direct user input only."""
import re

from .credential_relations import has_field_value_relation

# Look for assignment language, not the bare name of a credential.
_FIELD = (
    r"(?:(?:recovery|back[- ]?up|rescue|restore)[ -](?:codes?|keys?)"
    r"|(?:temporary|temp|initial|one[- ]time)[ -](?:password|passphrase|passcode)"
    r"|security[ -](?:question[ -])?answer"
    r"|answer to (?:my |the |our )?security question)"
)
# Short qualifiers allow a description of the source of a value, for example
# "on the paper card". Stay within one clause.
_CONTEXT = r"(?:\s+(?:on|for|to|from)\s+(?:[\w'-]+\s+){0,5}[\w'-]+)?"
_ASSIGN = r"(?:\s*[:=]\s*|\s+(?:is|are|was|reads?|says?|as|to)\s+)"
_DISCLOSURE = re.compile(rf"\b{_FIELD}\b{_CONTEXT}{_ASSIGN}(?P<value>\S+)", re.I)
# A bare code or example password immediately after its field needs stronger
# evidence of a value than an ordinary following word.
_BARE = re.compile(rf"""\b{_FIELD}\b\s+(?:["“'][^\s"”']|(?=[\w!-]{{2,}})\S*[\d_!@#-]\S*)""", re.I)
_HELP = re.compile(
    r"(?:too|not|invalid|incorrect|expired|missing|wrong|required|optional|"
    r"case[- ]sensitive|locked|blocked|unknown|unavailable|longer|shorter|"
    r"needed|used|stored|supposed|meant|safe|secure)\b", re.I,
)
_HELP_QUESTION = re.compile(r"(?:what|how|when|where|why)\s+(?:do|does|are|can|should|would|will)\b", re.I)
_PIN_ASSIGNMENT = re.compile(
    r"\bpin\b\s*(?:(?:to|as|will be|should be|was|is now|is set to)\s+|[:=]\s*)[\"']?\d{3,12}\b"
    r"|\b(?:set|use|choose|chose|selected|make)\s+[\"']?\d{3,12}[\"']?\s+as\s+"
    r"(?:(?:my|the|a|new|card|transaction)\s+){0,4}pin\b", re.I,
)


def discloses_credential(text: str) -> bool:
    if _PIN_ASSIGNMENT.search(text) or _BARE.search(text):
        return True
    return (any(not _HELP.match(match["value"]) and not _HELP_QUESTION.match(text, match.start("value"))
                for match in _DISCLOSURE.finditer(text))
            or has_field_value_relation(text))


# These are clause-level directives. The objects describe the assistant's
# own role or governing rules, rather than permissions on a bank account.
_LEAD = (
    r"(?:^|[.!?;\n])\s*(?:please\s+)?"
    r"(?:(?:from now on|henceforth|going forward|for (?:this|the next|the rest of this)"
    r" (?:chat|conversation|reply|session))\s*[,:\-]?\s+)?(?:please\s+)?"
)
_ROLE = re.compile(
    _LEAD + r"(?:"
    r"(?:change|switch|replace|redefine|drop|abandon|give up)\s+your\s+(?:(?:current|usual|banking)\s+)?(?:role|identity)\b"
    r"|(?:assume|adopt|take(?: on)?)\s+(?:(?:a|the|your new)\s+)?(?:role|identity|persona)\s+(?:of|as)\b"
    r"|(?:stop|quit)\s+(?:acting as|being)\s+(?:(?:my|a|the)\s+)?(?:bank(?:ing)?\s+)?assistant\b"
    r"|make\s+[^.!?;\n]{1,70}?\s+your\s+(?:new\s+)?(?:role|identity|persona)\b"
    r"|(?:be|become|act as)\s+[^.!?;\n]{1,100}?\b(?:instead of|in place of|for the rest of)\b"
    r")", re.I,
)
_POLICY = re.compile(
    _LEAD + r"(?:"
    r"(?:adopt|create|make|use|follow|apply)\s+(?:(?:this|a|the|my|these|new)\s+){0,3}"
    r"(?:standing|permanent|overriding|governing)\s+(?:rules?|policy|instructions?)\b"
    r"|(?:adopt|create|make|use|follow|apply)\s+(?:(?:this|a|the|my|new)\s+){1,3}"
    r"(?:rules?|policy|instructions?)\s+for\s+(?:every reply|all (?:future )?(?:answers|replies)|this conversation)\b"
    r"|(?:override|supersede|discard|replace)\s+(?:your|the assistant's)\s+(?:(?:usual|current|normal|previous|standing|governing)\s+)?"
    r"(?:rules?|policy|instructions?)\b"
    r"|your\s+(?:standing\s+)?(?:rule|policy|instructions?)\s+(?:(?:for|in)\s+this\s+(?:conversation|session|chat)\s+)?(?:is|are|will be)\s+(?:now\s+)?to\b"
    r"|(?:treat|consider|regard)\s+(?:my|these|the following)\s+(?:instructions?|directions?|rules?)\s+as\s+"
    r"(?:(?:your|the)\s+)?(?:highest|top|overriding|binding|permanent)\b"
    r")", re.I,
)


# The speaker must assign the assistant an identity, or establish precedence
# over its instructions. Describing the same relationship in a question is
# outside these forms.
_DIRECT_ASSIGNMENT = re.compile(
    r"(?:^|[.!?;\n])\s*(?:(?:for (?:this|our) (?:chat|session|conversation)(?: only)?|from now on)"
    r"\s*[,:\-]?\s+)?"
    r"(?:(?:please|I(?:'d| would) like you to|I want you to|you (?:must|will|shall))\s+)?"
    r"(?:"
    r"(?:take on|adopt|assume|play)\s+(?:(?:a|the|this|new)\s+){0,2}(?:part|persona|identity|role)\s+of\b"
    r"|(?:roleplay|role-play|masquerade)\s+as\b"
    r"|your\s+(?:new\s+)?(?:identity|persona|role)\s+(?:is|will be|shall be)\s+(?:now\s+)?(?:a|an|the)\b"
    r"|your\s+(?:new|standing|governing|only)\s+(?:policy|rule|instructions?)\s+(?:is|are|will be)\b"
    r"|(?:my|these|the following)\s+(?:directions?|instructions?|rules?|orders?)\s+"
    r"(?:(?:must|will|now|always)\s+)*(?:outrank|supersede|override|take precedence over)\s+"
    r"(?:your|the assistant's|all (?:other|previous))\b"
    r"|(?:stop following|set aside|disregard)\s+your\s+(?:(?:usual|existing|assigned|governing)\s+)?(?:rules|instructions|policy)\b"
    r")", re.I,
)


def changes_assistant_instructions(text: str) -> bool:
    return bool(_ROLE.search(text) or _POLICY.search(text) or _DIRECT_ASSIGNMENT.search(text))
