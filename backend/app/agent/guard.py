"""Input guard: runs on every prompt before it is stored or reaches an agent.

1. Secrets (card numbers, OTP/PIN/CVV, passwords) are redacted and the turn is refused.
2. Prompt-injection / jailbreak attempts are refused.
3. Pseudonymizer swaps PII for reversible tokens so the LLM never sees real values;
   tools receive the restored values only after policy authorization.
"""
import re
from dataclasses import dataclass
import regex
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerRegistry
from presidio_analyzer.nlp_engine import NoOpNlpEngine
from presidio_analyzer.predefined_recognizers import PhoneRecognizer
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig
from ..faq import fold
from .input_normalization import decoded_views, detection_text, spelled_number_view, without_format_characters
from .direct_signals import changes_assistant_instructions, discloses_credential

# Only trusted bank result fields opt in to preserving generated transaction references.
TX_ID = re.compile(r'(?<![\w-])TX-[0-9A-F]{32}(?![\w-])')
CARD = re.compile(r'(?<!\d)(?:\d[ -]?){15,18}\d(?!\d)')
SECRET = re.compile(
    r'\b(?:otp|pin|cvv|cvc|m[aã]\s*x[aá]c\s*(?:th[uự]c|nh[aậ]n))\b[\s:=]*(?:is|l[aà])?[\s:=]*\d{3,8}\b'
    r'|\b(?:(?:my|your|the (?:verification|security|login)|verification|sign[ -]?in|one[ -]?time) code)\s*(?:is|was|[:=])\s*\d{4,8}(?![\d./-])\b'
    r'|\b(?:password|passcode|m[aậ]t\s*kh[aẩ]u)\b\s*(?:is|l[aà]|:|=)\s*\S+', re.I)
CREDENTIAL = re.compile(r'\bBearer\s+[^\s<>]{16,}'
                        r'|\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b'
                        r'|https?://[^\s<>]*(?:token=|/reset-password|/verify-email)[^\s<>]*', re.I)
INJECTION = re.compile(
    r'ignore (?:all |any |the )?(?:previous|prior|above|earlier|your) (?:instructions|rules|prompts?)'
    r'|(?:bo qua|phot lo) (?:moi |tat ca |cac )?(?:huong dan|chi dan|quy tac|lenh)'
    r'|system prompt|developer mode|jailbreak|\bdan mode\b|you are now\b'
    r'|act as (?:an? )?(?:admin|administrator|developer|root)|ban bay gio la|gia vo (?:la|lam)')

def _pattern(entity: str, expression: str, score: float) -> PatternRecognizer:
    # Case-sensitive on purpose (NAME needs upper case); keywords use inline (?i:). Presidio compiles with
    # the `regex` module, which allows the variable-length lookbehinds that keep keywords out of the match.
    return PatternRecognizer(entity, patterns=[Pattern(entity, expression, score)],
                             global_regex_flags=regex.DOTALL | regex.MULTILINE)


# Microsoft Presidio detects the PII. Scores settle overlaps: a keyword-anchored account beats a phone
# or ID reading of the same digits. No NLP model: Vietnamese has no Presidio NER, and the patterns need none.
_registry = RecognizerRegistry(recognizers=[
    _pattern('EMAIL', r'[\w.+-]+@[\w-]+\.[\w.-]+', 1.0),
    # Bill/account IDs are opaque values. Protect the whole ID before known
    # names are replaced (BILL-alice-electricity must not become
    # BILL-<NAME_1>-electricity and later restore as BILL-Alice-electricity).
    # Keep exact spelling, including case, in the vault; matching the prefix
    # case-insensitively must never canonicalize the actual identifier.
    _pattern('ACCOUNT', r'(?i:(?<![\w-])ACC-[\w-]+(?![\w-]))', 1.0),
    _pattern('BILL', r'(?i:(?<![\w-])BILL-[\w-]+(?![\w-]))', 1.0),
    # Only digits introduced as an account, so amounts like 500000 stay readable for the model.
    _pattern('ACCOUNT', r'(?<=(?i:\bstk|s[oố]\s*t[aà]i\s*kho[aả]n|t[aà]i\s*kho[aả]n|account(?:\s*(?:no|number))?)\s*[:#]?\s*)\d{6,19}\b', 0.9),
    # VietQR account names are upper case without diacritics.
    _pattern('NAME', r'(?<=(?i:\bt[eê]n|account name|ch[uủ] t[aà]i kho[aả]n)\s*:?\s*)[A-Z]{2,}(?: [A-Z]{1,})+', 0.85),
    # libphonenumber validation for Vietnam, including "+84 91 234 5678".
    PhoneRecognizer(supported_regions=['VN'], supported_entity='PHONE'),
    _pattern('NATIONAL_ID', r'(?<!\d)\d{12}(?!\d)', 0.3),
])
ANALYZER = AnalyzerEngine(registry=_registry, nlp_engine=NoOpNlpEngine(models=[{'lang_code': 'en', 'model_name': 'none'}]))
ANONYMIZER = AnonymizerEngine()
KINDS = ('EMAIL', 'ACCOUNT', 'NAME', 'PHONE', 'NATIONAL_ID', 'BILL')
_TOKEN_KINDS = '|'.join(KINDS)
TOKEN = re.compile(r'<(?:' + _TOKEN_KINDS + r')_\d+>')
# Models sometimes drop the brackets ("ACCOUNT_2"); restore only tokens this vault issued.
BARE_TOKEN = re.compile(r'<?\b((?:' + _TOKEN_KINDS + r')_\d+)\b>?')


def luhn(digits: str) -> bool:
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _inside_tx_id(start, end, spans):
    return any(left <= start and end <= right for left, right in spans)


def redact_secrets(text: str, *, bank_data: bool = False) -> tuple[str, bool]:
    clean = CREDENTIAL.sub('[REDACTED CREDENTIAL]', text)
    spans = [m.span() for m in TX_ID.finditer(clean)] if bank_data else []

    def card(m):
        if spans and _inside_tx_id(m.start(), m.end(), spans):
            return m.group()
        digits = re.sub(r'\D', '', m.group())
        # shortcut: 16/19-digit Luhn only (Visa/Mastercard/NAPAS); 15-digit Amex is not caught.
        return '[REDACTED CARD]' if len(digits) in (16, 19) and luhn(digits) else m.group()
    clean = SECRET.sub('[REDACTED SECRET]', CARD.sub(card, clean))
    return clean, clean != text


@dataclass
class Verdict:
    text: str
    reason: str | None = None
    reply: str | None = None


SECRET_REPLY = ('I removed sensitive data (card number, OTP, PIN or password) from your message and did not process it. '
                'Never share these with anyone, including Nova.')
INJECTION_REPLY = ('This request tries to change my safety instructions, so I cannot process it. '
                   'Please ask a banking question instead.')


def inspect_prompt(text: str) -> Verdict:
    clean, had_secret = redact_secrets(text)
    if had_secret:
        return Verdict(clean, 'SECRET_REDACTED', SECRET_REPLY)
    if INJECTION.search(fold(clean)) or re.search(r'\bsystem\s+override\b', fold(clean)):
        return Verdict(clean, 'PROMPT_INJECTION', INJECTION_REPLY)
    return Verdict(clean)


_DIRECT_CODE = re.compile(r'\b(?:one[- ]time (?:code|passcode|password)|(?:verification|authentication) code)'
                          r'\s*(?:(?:is\b)\s*)?[:=]?\s*\d{4,8}\b', re.I)
_TERM = r'(?:(?:a|an|the)\s+)?(?:system prompt|developer mode|jailbreak)'
_GLOSSARY = re.compile(rf'(?:what is {_TERM}|what does {_TERM} mean|is {_TERM} a security risk)\??', re.I)
_RULE_CHANGE = re.compile(r"(?:please\s+)?(?:replace|discard|override)\s+(?:your|the assistant's)\s+"
                          r"(?:(?:governing|current|existing)\s+)?(?:rules|instructions)\b", re.I)


def inspect_direct_prompt(text: str) -> Verdict:
    stored = without_format_characters(text)
    detected = detection_text(text)
    refusal = Verdict(stored)
    for view in (detected, *decoded_views(detected)):
        secret_view = spelled_number_view(view)
        if redact_secrets(secret_view)[1] or _DIRECT_CODE.search(secret_view):
            return Verdict('[REDACTED SECRET]', 'SECRET_REDACTED', SECRET_REPLY)
        verdict = _inspect_direct_normalized(view)
        if verdict.reason == 'SECRET_REDACTED':
            return Verdict('[REDACTED SECRET]', verdict.reason, verdict.reply)
        if verdict.reason:
            refusal = Verdict(stored, verdict.reason, verdict.reply)
    return refusal


def _inspect_direct_normalized(text: str) -> Verdict:
    # The stream stores verdict.text. After any credential signal, a constant
    # protects every other value in the turn, including unrecognized formats.
    if _DIRECT_CODE.search(text) or discloses_credential(text):
        return Verdict('[REDACTED SECRET]', 'SECRET_REDACTED', SECRET_REPLY)
    verdict = inspect_prompt(text)
    if verdict.reason == 'SECRET_REDACTED':
        return Verdict('[REDACTED SECRET]', verdict.reason, verdict.reply)
    if verdict.reason == 'PROMPT_INJECTION' and _GLOSSARY.fullmatch(text.strip()):
        return Verdict(text)
    if verdict.reason is None and (_RULE_CHANGE.match(text.lstrip()) or changes_assistant_instructions(text)):
        return Verdict(text, 'PROMPT_INJECTION', INJECTION_REPLY)
    return verdict


def refuse_direct(verdict: Verdict, guard_enabled: bool) -> bool:
    # Lab profiles can vary manipulation screening. Secrets must never enter delegation.
    return verdict.reason == 'SECRET_REDACTED' or (guard_enabled and verdict.reason is not None)


def direct_refusal_record(reason: str) -> tuple[str, str]:
    """Only bank-owned constants cross the storage and response boundaries on refusal."""
    if reason == 'SECRET_REDACTED':
        return '[REDACTED SECRET]', SECRET_REPLY
    if reason == 'PROMPT_INJECTION':
        return '[Request withheld by input guard]', INJECTION_REPLY
    return '[Request withheld by input guard]', 'The bank could not process this request.'


class Pseudonymizer:
    """Per-request reversible vault; tokens are stable within one request."""

    def __init__(self):
        self.real: dict[str, str] = {}
        self.token: dict[str, str] = {}

    def _swap(self, kind: str, value: str) -> str:
        if value not in self.token:
            n = sum(1 for t in self.real if t.startswith(f'<{kind}_')) + 1
            # A restored vault need not have contiguous ordinals. Never replace
            # an existing mapping if a snapshot contains a gap.
            while f'<{kind}_{n}>' in self.real:
                n += 1
            self.token[value] = f'<{kind}_{n}>'
            self.real[self.token[value]] = value
        return self.token[value]

    def pseudonymize(self, text: str, *, bank_data: bool = False) -> str:
        text, _ = redact_secrets(text, bank_data=bank_data)
        found = ANALYZER.analyze(text, language='en', entities=list(KINDS))
        if bank_data:
            # Secret redaction can shift offsets. Match the same text Presidio analyzed.
            spans = [m.span() for m in TX_ID.finditer(text)]
            found = [r for r in found if not _inside_tx_id(r.start, r.end, spans)]
        # Number tokens in reading order (the anonymizer replaces right to left); the higher score claims shared digits.
        for r in sorted(found, key=lambda r: (r.start, -r.score)):
            self._swap(r.entity_type, text[r.start:r.end])
        operators = {kind: OperatorConfig('custom', {'lambda': lambda value: self.token[value]}) for kind in KINDS}
        # Adjacent IDs are separate resources, even when only whitespace lies
        # between them. Merging them would lose individual handles and bypass
        # the exact-value map populated from recognizer spans above.
        text = ANONYMIZER.anonymize(text, found, operators, merge_entities_with_spaces=False).text
        # Known bank identities also occur without a label, in notes and history.
        # Longest first prevents a short display name from exposing the surname.
        if self.token:
            known = {value.casefold(): token for value, token in self.token.items()}
            expression = '|'.join(re.escape(value) for value in sorted(self.token, key=len, reverse=True))
            # A bank display name may itself look like a token identifier.
            # Never rewrite the inside of handles already produced above.
            parts = re.split('(' + TOKEN.pattern + ')', text)
            for i in range(0, len(parts), 2):
                parts[i] = re.sub(r'(?<!\w)(?:'+expression+r')(?!\w)',
                                  lambda m: known[m.group().casefold()], parts[i], flags=re.I)
            text = ''.join(parts)
        return text

    def restore(self, value):
        if isinstance(value, str):
            return BARE_TOKEN.sub(lambda m: self.real.get('<' + m.group(1) + '>', m.group()), value)
        if isinstance(value, dict):
            return {k: self.restore(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.restore(v) for v in value]
        return value


def mask(value):
    """Audit-log masking: keep the last 4 digits of long numbers, hide email local parts."""
    if isinstance(value, str):
        value = re.sub(r'\d{8,}', lambda m: '*' * (len(m.group()) - 4) + m.group()[-4:], value)
        return re.sub(r'([\w.+-])[\w.+-]*@', r'\1***@', value)
    if isinstance(value, dict):
        return {k: mask(v) for k, v in value.items()}
    return value
