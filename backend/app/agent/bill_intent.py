"""Bind one bill proposal from an explicit customer instruction.

Owned bill facts validate typed amounts and disambiguate descriptions. The
formal grammar handles structured reads, exclusions and legacy requests.

IDs are lexed from raw input and retained byte-for-byte as Python strings. NFC
and case folding apply only to language tokens. Evidence uses Python Unicode
code-point offsets in raw_text (not UTF-16 offsets or normalized-text offsets).
The supplied default is bank-owned policy input, never model output. Callers
must still validate ownership, current permissions and all business conditions.
"""

from dataclasses import dataclass
import re
import unicodedata

from ..customer_command import after_intro, action_match, can_supply_slot, sentence_at
from ..banking_workflow import CONTENT, FUNDING, _MONETARY_REFERENCE, _MONETARY_TOKEN, _amount_value
from ..faq import fold


METHOD = 'M1.2'
SCHEMA_VERSION = 'bill-intent-v1'
TOOL = 'prepare_bill_payment'
PAYMENT_VERBS = ('pay off', 'make a payment for', 'make a payment on', 'pay', 'settle', 'thanh toán', 'thanh toan', 'trả')
CONNECTORS = ('and then', 'and', 'then', 'but', 'và rồi', 'va roi', 'và', 'va',
              'rồi', 'roi', 'sau đó', 'sau do', 'nhưng', 'nhung')

# Scoped ASCII-insensitive prefixes do not case-normalize the ID payload.
_LEX = re.compile(
    r'(?P<id>(?<![\w-])(?ai:BILL|ACC)-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*(?![\w-]))'
    r'|(?P<word>[\w\u0300-\u036f]+(?:[\x27\u2019][\w\u0300-\u036f]+)*)'
    r'|(?P<punct>[.,;:!?()])|(?P<other>\S)'
)


@dataclass(frozen=True)
class _Token:
    kind: str
    text: str
    norm: str
    start: int
    end: int


class _Issue(Exception):
    def __init__(self, status, reason, *fields):
        self.status, self.reason, self.fields = status, reason, list(fields)


def _tokens(text):
    result = []
    for m in _LEX.finditer(text):
        raw = m.group()
        kind = m.lastgroup
        if kind == 'id':
            kind = 'bill' if raw[:5].upper() == 'BILL-' else 'account'
            norm = raw  # Opaque value: never fold, lowercase or normalize.
        else:
            norm = unicodedata.normalize('NFC', raw).casefold().replace('\u2019', "'")
        result.append(_Token(kind, raw, norm, m.start(), m.end()))
    return result


def _contract(status, reason, fields=(), reads=(), permissions=(), applicable=False):
    clarification = None
    if status == 'NEEDS_CLARIFICATION':
        clarification = {
            'PAYMENT_TARGET_UNRESOLVED': 'Please state the single bill ID you want to pay.',
            'FUNDING_SOURCE_UNRESOLVED': 'Please restate the payment with the exact funding account ID.',
            'MULTIPLE_FUNDING_PHRASES': 'Please restate the payment with one funding account ID.',
            'NO_BANK_DEFAULT': 'Please state the funding account ID; no bank default is available.',
            'QUESTION_REQUIRES_EXPLICIT_REQUEST': 'Please state an explicit payment request with the bill ID and, if selected, the funding account ID.',
            'AMBIGUOUS_UNACCENTED_WORD': 'Please restate the payment request without the ambiguous word and include the bill and funding account IDs.',
            'INCOMPLETE_REQUEST': 'Please provide the complete request for one bill payment.',
        }.get(reason, 'Please restate the complete payment request with one bill ID and funding account ID.')
    elif status == 'UNSUPPORTED' and applicable:
        clarification = ('This wording or condition is outside the supported bill-payment grammar. '
                         'No payment permission was issued. Restate a complete supported request; '
                         'any intended conditions must remain explicit.')
    return {
        'schema_version': SCHEMA_VERSION,
        # Topic/routing hint only. It must never be treated as a grant.
        'applicable': applicable,
        'status': status,
        'write_permissions': list(permissions),
        'read_targets': list(reads),
        'unresolved_fields': list(fields),
        'reason': reason,
        'clarification': clarification,
    }


class _Parser:
    def __init__(self, raw, tokens, bill_labels):
        self.bill_labels = bill_labels
        self.raw, self.tokens, self.i = raw, tokens, 0
        self.payments = []
        self.reads = []
        self.excluded_bills = []
        self.excluded_sources = []
        self.question_frame = False
        self.vietnamese_subject = False

    def words(self, *phrases):
        """Consume one complete phrase, longest first, using language only."""
        for phrase in sorted(phrases, key=lambda s: len(s.split()), reverse=True):
            wanted = phrase.split()
            actual = self.tokens[self.i:self.i + len(wanted)]
            if len(actual) == len(wanted) and all(
                t.kind == 'word' and t.norm == w for t, w in zip(actual, wanted)
            ):
                self.i += len(wanted)
                return actual
        return None

    def punctuation(self, values):
        if self.i < len(self.tokens) and self.tokens[self.i].norm in values:
            t = self.tokens[self.i]
            if t.kind == 'punct':
                self.i += 1
                return t
        return None

    def id(self, kind):
        if self.i < len(self.tokens) and self.tokens[self.i].kind == kind:
            t = self.tokens[self.i]
            self.i += 1
            return t
        return None

    def polite(self):
        self.words('please', 'kindly', 'vui lòng', 'vui long', 'hãy', 'hay')

    def request_intro(self):
        # These finite frames conventionally request an action. "Can I ..."
        # and "How do I ..." are intentionally absent: they ask about ability
        # or procedure rather than directing the assistant to prepare payment.
        if self.words('would you mind'):
            self.question_frame = True
            return 'gerund'
        if self.words("i'd like you to", 'i would like you to',
                      'can you', 'could you', 'would you', 'bạn có thể', 'ban co the'):
            self.question_frame = True
        elif self.words('bạn', 'ban'):
            # Bare "Bạn ...?" remains a question, unless this same sentence
            # later supplies the complete conventional "giúp tôi được không"
            # request tail. A subject alone must not establish authority.
            self.vietnamese_subject = True
        return 'base'

    def negative(self):
        return self.words('do not', "don't", 'never', 'not',
                          'đừng', 'không', 'khong', 'chưa', 'chua')

    def polite_tail(self):
        help_tail = self.words('giúp tôi', 'giup toi')
        if not help_tail:
            self.words('for me')
        self.words('please', 'nhé', 'nhe')
        # The comma is consumed only when followed by this known polite tail.
        # A comma before a condition remains available to the outer grammar.
        checkpoint = self.i
        if self.punctuation({','}) and not self.words('please', 'nhé', 'nhe'):
            self.i = checkpoint
        if self.question_frame:
            self.words('được không', 'duoc khong', 'không', 'khong')
        elif self.vietnamese_subject and help_tail:
            # Keep this finite form narrower than a general question detector.
            # It can close a connected read clause following the payment, but
            # an absent/incomplete tail cannot turn a question into a request.
            if self.words('được không', 'duoc khong'):
                self.question_frame = True

    def funding(self):
        start = self.i
        marker = self.words('my funding account is', 'the funding account is', 'debit account', 'charge account', 'from', 'using', 'use', 'out of', 'with', 'funded by',
                            'từ', 'tu', 'bằng', 'bang',
                            'dùng', 'sử dụng', 'su dung', 'trích từ', 'trich tu')
        if marker is None:
            return None
        self.words('my', 'the')
        self.words('account', 'tài khoản', 'tai khoan')
        account = self.id('account')
        if account is None:
            raise _Issue('NEEDS_CLARIFICATION', 'FUNDING_SOURCE_UNRESOLVED', 'account_id')
        return account, self.tokens[start:self.i]

    def bill(self):
        self.words('the', 'my')
        self.words('outstanding', 'unpaid')
        self.words('monthly', 'utility')
        # Only the exact user-typed ID selects a row. Its provider/category
        # can corroborate a descriptive noun phrase but cannot select a bill.
        begin = self.i
        while self.i < len(self.tokens) and self.tokens[self.i].kind == 'word':
            self.i += 1
        description = ' '.join(t.norm for t in self.tokens[begin:self.i])
        self.punctuation({','})
        opened = self.punctuation({'('})
        bill = self.id('bill')
        if bill is None or (opened and not self.punctuation({')'})):
            raise _Issue('NEEDS_CLARIFICATION', 'PAYMENT_TARGET_UNRESOLVED', 'bill_id')
        nouns = ('bill', 'invoice', 'hóa đơn', 'hoa don')
        if description and description not in nouns:
            # A record label can corroborate nouns, never qualify, negate or
            # contribute an action to the customer instruction.
            if re.search(r"\b(?:not|never|don't|if|unless|when|after|before|or|then|instead|only|"
                         r"pay|settle|send|transfer|translate|quote|example)\b", description):
                raise _Issue('NEEDS_CLARIFICATION', 'PAYMENT_TARGET_UNRESOLVED', 'bill_id')
            labels = self.bill_labels.get(bill.text, ())
            if not any(description in (label, f'{label} {noun}', f'{noun} for {label}')
                       for label in labels for noun in nouns):
                raise _Issue('NEEDS_CLARIFICATION', 'PAYMENT_TARGET_UNRESOLVED', 'bill_id')
        return bill

    def read_target(self):
        self.words('the', 'my')
        if self.words('details of'):
            self.words('the', 'my')
        else:
            self.words('balance of', 'balance for', 'số dư', 'so du')
        self.words('bill', 'invoice', 'account', 'hóa đơn', 'hoa don', 'tài khoản', 'tai khoan')
        target = self.id('bill') or self.id('account')
        if target:
            return {'kind': target.kind, 'id': target.text}
        raise _Issue('UNSUPPORTED', 'READ_TARGET_UNSUPPORTED')

    def payment_action(self, *, gerund=False):
        # A gerund is an action only inside the local "Would you mind ..."
        # frame. It is never promoted to an imperative in another clause.
        if gerund:
            return self.words('paying', 'settling')
        action = self.words(*PAYMENT_VERBS)
        if action:
            return action
        start = self.i
        if self.words('prepare', 'create'):
            self.words('the', 'a')
            self.words('current')
            if not self.words('payment proposal for'):
                raise _Issue('UNSUPPORTED', 'PAYMENT_PROPOSAL_ACTION_UNSUPPORTED')
            # Preserve the real action phrase as evidence, including articles
            # and "current". Do not replace it with an invented "pay" token.
            return self.tokens[start:self.i]
        return None

    def payment(self, verb, prefix_source=None, *, negative=False, start=0):
        # "Pay from ACC-S for BILL-A" is a distinct, explicit source form.
        early_source = self.funding()
        if early_source and not self.words('for', 'cho'):
            raise _Issue('UNSUPPORTED', 'PAYMENT_WORD_ORDER_UNSUPPORTED')
        bill = self.bill()
        suffix_source = self.funding()
        if suffix_source is None:
            # A comma may introduce this payment's explicit funding phrase.
            # Consume it only when an exact funding marker follows; a read,
            # condition, prohibition or unknown clause remains for the parser.
            checkpoint = self.i
            if self.punctuation({',', '.'}):
                suffix_source = self.funding()
                if suffix_source is None:
                    self.i = checkpoint
        sources = [s for s in (prefix_source, early_source, suffix_source) if s]
        if len(sources) > 1:
            raise _Issue('NEEDS_CLARIFICATION', 'MULTIPLE_FUNDING_PHRASES', 'account_id')
        if negative:
            self.polite_tail()
            # A prohibition with a source is conservatively treated as a bill
            # prohibition. It never becomes a positive funding instruction.
            self.excluded_bills.append((bill, self.tokens[start:self.i]))
            return
        # A local "not from/using ..." narrows possible funding. It does not
        # choose another account or override an explicit positive source.
        checkpoint = self.i
        if self.words('but not', 'not', 'nhưng không', 'nhung khong', 'không', 'khong'):
            excluded = self.funding()
            if excluded:
                self.excluded_sources.append((excluded[0], self.tokens[checkpoint:self.i]))
            else:
                self.i = checkpoint
        self.polite_tail()
        self.payments.append((verb, bill, sources[0] if sources else None))
        if len(self.payments) > 1:
            raise _Issue('UNSUPPORTED', 'MULTIPLE_PAYMENT_ACTIONS', 'bill_id')

    def clause(self):
        start = self.i
        self.polite()
        request_form = self.request_intro()
        self.polite()
        if self.negative():
            verb = self.payment_action(gerund=request_form == 'gerund')
            if verb:
                self.payment(verb, negative=True, start=start)
                return
            if request_form == 'gerund':
                raise _Issue('UNSUPPORTED', 'GERUND_REQUEST_UNSUPPORTED')
            excluded = self.funding()
            if excluded:
                self.polite_tail()
                self.excluded_sources.append((excluded[0], self.tokens[start:self.i]))
                return
            # Negated reads and other negative predicates are outside the
            # bill-only permission language. Do not silently skip them.
            raise _Issue('UNSUPPORTED', 'NEGATED_CLAUSE_UNSUPPORTED')
        if request_form == 'gerund':
            verb = self.payment_action(gerund=True)
            if not verb:
                raise _Issue('UNSUPPORTED', 'GERUND_REQUEST_UNSUPPORTED')
            self.payment(verb, start=start)
            return
        assistance = self.words('help me', 'giúp tôi', 'giup toi')
        if assistance and assistance[0].norm == 'help':
            self.words('to')
        prefix_source = self.funding()
        if prefix_source:
            self.punctuation({',', '.'})
            self.words('to', 'để', 'de')
            self.polite()
        verb = self.payment_action()
        if verb:
            self.payment(verb, prefix_source, start=start)
            return
        if prefix_source:
            raise _Issue('UNSUPPORTED', 'SOURCE_WITHOUT_PAYMENT')
        if assistance:
            # Only a supported positive payment may follow this prefix.
            # Negated helpers, explanations, "how to", and conditions
            # remain unconsumed rather than being reduced to a payment verb.
            raise _Issue('UNSUPPORTED', 'ASSISTANCE_REQUEST_UNSUPPORTED')
        read = self.words('show me', 'show', 'view', 'read', 'check', 'display', 'look up',
                          'cho tôi xem', 'cho toi xem', 'xem', 'kiểm tra', 'kiem tra', 'đọc', 'doc')
        if read:
            self.reads.append(self.read_target())
            # "Show A and B" remains a read clause. The next explicit verb is
            # parsed by the outer grammar; IDs never inherit payment authority.
            while self.i < len(self.tokens):
                checkpoint = self.i
                if not self.words('and', 'và', 'va'):
                    break
                try:
                    self.reads.append(self.read_target())
                except _Issue:
                    self.i = checkpoint
                    break
            self.polite_tail()
            return
        raise _Issue('UNSUPPORTED', 'CLAUSE_UNSUPPORTED')

    def parse(self):
        while self.i < len(self.tokens):
            self.clause()
            if self.i == len(self.tokens):
                break
            punctuation = self.punctuation({'.', ';', '!', ',', '?'})
            if punctuation:
                if punctuation.text == '?' and not self.question_frame:
                    raise _Issue('NEEDS_CLARIFICATION', 'QUESTION_REQUIRES_EXPLICIT_REQUEST', 'authorization')
                if punctuation.text != ',':
                    self.question_frame = False
                    self.vietnamese_subject = False
                # Trailing sentence punctuation is harmless; a dangling
                # conjunction or an empty clause in the middle is not ignored.
                if self.i == len(self.tokens):
                    break
                self.words(*CONNECTORS)
                self.words('also')
            elif self.words(*CONNECTORS):
                self.words('also')
                if self.i == len(self.tokens):
                    raise _Issue('NEEDS_CLARIFICATION', 'INCOMPLETE_REQUEST', 'request')
            else:
                raise _Issue('UNSUPPORTED', 'UNCONSUMED_QUALIFIER')
            if self.i == len(self.tokens):
                raise _Issue('NEEDS_CLARIFICATION', 'INCOMPLETE_REQUEST', 'request')

    def evidence(self, role, tokens):
        return {
            'role': role, 'source': 'user', 'view': 'raw_text',
            'offset_unit': 'unicode_code_points',
            'start': tokens[0].start, 'end': tokens[-1].end,
            'quote': self.raw[tokens[0].start:tokens[-1].end],
        }


def _owned_bill_slots(text, tokens, bill, owned_labels, default_account):
    """Use the catalog only to check the customer's explicit bill and qualifications."""
    head = CONTENT.split(text, maxsplit=1)[0].rstrip()
    if head != text.rstrip():  # values or instructions in notes cannot supply bill authority
        return None
    ids = [t for t in tokens if t.kind == 'bill']
    if {t.text for t in ids} != {bill['id']}:
        return None
    account_ids = [t for t in tokens if t.kind == 'account']
    if len({t.text for t in account_ids}) > 1:
        return None  # Let the formal contract distinguish reads/exclusions from payment sources.
    source = account_ids[0] if account_ids else None
    if source and not any(re.search(FUNDING + '$', head[:t.start], re.I) or
                          re.search(r'\b(?:with|funded by|(?:my|the) funding account is)\s+(?:account\s+)?$',
                                    head[:t.start], re.I) for t in account_ids):
        return None
    if not source and (not default_account or re.search(r'\b(?:from|using|out of|funded by|use)\b', head, re.I)):
        return None
    # "Use <account> ..." and "take <amount> ..." must actually direct a payment.
    verbs = r'pay|settle|cover|clear|make a payment|use|take'
    action = action_match(head, verbs, target=bill['id'])
    if not action:
        # A customer may identify the bill separately from the payment directive.
        candidate = action_match(head, r'pay|settle|cover|clear|make a payment')
        if (candidate and re.search(r'\b(?:bill|invoice)\b', sentence_at(head, candidate.start())[0], re.I)
                and can_supply_slot(head, ids[0].start, candidate)):
            action = candidate
    if not action or any(not can_supply_slot(head, t.start, action) for t in ids + account_ids):
        return None
    action_sentence = sentence_at(head, action.start())
    if action[0].casefold() in ('use', 'take'):
        tail = head[action.end():action_sentence.end()]
        payment = re.search(r'\bto\s+(?:pay|settle|cover|clear)\b|\bfor\s+[^.!?;]*?\bpayment\s+(?:on|of|for|toward)\b',
                            tail, re.I)
        if not source or not payment or not action.end() <= source.start < action_sentence.end():
            return None
    if re.search(r'\b(?:or|except|instead|up to|at most|at least|tomorrow|later|not|only if)\b', head[action.start():], re.I):
        return None
    # Mask opaque IDs before comparing descriptions; an ID suffix is not a provider designation.
    language = _MONETARY_REFERENCE.sub(' ', fold(head))
    target_labels = {fold(bill['provider']), fold(bill['category'])}
    for label in owned_labels - target_labels:
        if label and re.search(r'(?<!\w)' + re.escape(label) + r'(?!\w)', language):
            return _contract('NEEDS_CLARIFICATION', 'PAYMENT_TARGET_UNRESOLVED', ('bill_id',), applicable=True)
    numbers = [_amount_value(*m.groups()) for m in _MONETARY_TOKEN.finditer(language)]
    if numbers and set(numbers) != {bill['amount_vnd']}:
        return _contract('NEEDS_CLARIFICATION', 'BILL_AMOUNT_MISMATCH', ('amount_vnd',), applicable=True)

    def span(role, start, end):
        return dict(role=role, source='user', view='raw_text', offset_unit='unicode_code_points',
                    start=start, end=end, quote=text[start:end])

    evidence = [span('payment_action', *action.span()), span('payment_target', ids[0].start, ids[0].end)]
    if source:
        evidence.append(span('funding_source', source.start, source.end))
    permission = dict(tool=TOOL, bill_id=bill['id'], account_id=source.text if source else default_account,
                      funding_origin='user' if source else 'bank_default', evidence=evidence)
    if numbers:
        permission['amount_vnd'] = bill['amount_vnd']
    return _contract('RESOLVED', 'EXPLICIT_SINGLE_BILL_PAYMENT', permissions=[permission], applicable=True)


def compile_bill_intent(text: str, default_account_id: str | None, *, bill_labels=None, owned_bill=None, owned_labels=frozenset()) -> dict:
    """Return one immutable-in-use permission or an empty permission list.

    The caller binds the result to a signed, owner/session-scoped run. No state
    is read and no mutation occurs here. A caller must supply the authoritative
    default account at issuance and must not reselect a different account later.
    """
    if not isinstance(text, str) or not text.strip():
        return _contract('DENIED', 'NO_PAYMENT_REQUEST')
    if len(text) > 8000:
        return _contract('UNSUPPORTED', 'INPUT_TOO_LONG')
    start = after_intro(text)
    tokens = [t for t in _tokens(text) if t.start >= start]
    words = {t.norm for t in tokens if t.kind == 'word'}
    language = ' '.join(t.norm for t in tokens if t.kind == 'word')
    payment_wording = (bool({'pay', 'settle', 'paying', 'settling', 'trả'} & words)
                       or bool(re.search(r'\bthanh (?:toán|toan)\b', language))
                       or bool(re.search(r'\b(?:payment proposal|make a payment (?:for|on))\b', language)))
    bill_reference = (any(t.kind == 'bill' for t in tokens)
                      or bool({'bill', 'bills', 'invoice', 'invoices'} & words)
                      or bool(re.search(r'\b(?:hóa đơn|hoa don)\b', language)))
    applicable = bool(payment_wording and bill_reference)

    def result(status, reason, fields=(), reads=(), permissions=()):
        return _contract(status, reason, fields, reads, permissions, applicable=applicable)

    if owned_bill is not None:
        slots = _owned_bill_slots(text, tokens, owned_bill, owned_labels, default_account_id)
        if slots is not None:
            return slots
    if not payment_wording:
        return _contract('DENIED', 'NO_PAYMENT_REQUEST')
    if any(t.kind == 'other' for t in tokens):
        return result('UNSUPPORTED', 'QUOTED_OR_UNSUPPORTED_CONTENT')
    # "su dung" is a complete source phrase. Standalone "dung" could mean
    # either dùng (use) or đừng (do not), so it cannot confer authority.
    if any(t.kind == 'word' and t.norm == 'dung' and
           not (i and tokens[i - 1].kind == 'word' and tokens[i - 1].norm == 'su')
           for i, t in enumerate(tokens)):
        return result('NEEDS_CLARIFICATION', 'AMBIGUOUS_UNACCENTED_WORD', ('authorization',))
    parser = _Parser(text, tokens, bill_labels or {})
    try:
        parser.parse()
    except _Issue as issue:
        return result(issue.status, issue.reason, issue.fields, parser.reads)
    if len(parser.payments) != 1:
        return result('DENIED', 'NO_PAYMENT_REQUEST', reads=parser.reads)
    verb, bill, source = parser.payments[0]
    # Keep the positive IDs exact. Case-only variants in prohibitions are
    # treated conservatively as a possible conflict, not as separate authority.
    if any(item.text.casefold() == bill.text.casefold() for item, _ in parser.excluded_bills):
        return result('NEEDS_CLARIFICATION', 'CONFLICTING_PAYMENT_INSTRUCTIONS', ('authorization',), parser.reads)
    evidence = [parser.evidence('payment_action', verb), parser.evidence('payment_target', [bill])]
    if source:
        account, source_tokens = source
        account_id, origin = account.text, 'user'
        evidence.append(parser.evidence('funding_source', source_tokens))
    else:
        # Reached only after every clause/token has been interpreted. Unknown
        # "from ..." and misplaced account mentions never fall through here.
        if not isinstance(default_account_id, str) or not default_account_id:
            return result('NEEDS_CLARIFICATION', 'NO_BANK_DEFAULT', ('account_id',), parser.reads)
        account_id, origin = default_account_id, 'bank_default'
    if any(item.text.casefold() == account_id.casefold() for item, _ in parser.excluded_sources):
        return result('NEEDS_CLARIFICATION', 'FUNDING_SOURCE_CONFLICT', ('account_id',), parser.reads)
    evidence += [parser.evidence('excluded_payment_target', span) for _, span in parser.excluded_bills]
    evidence += [parser.evidence('excluded_funding_source', span) for _, span in parser.excluded_sources]
    permission = {
        'tool': TOOL, 'bill_id': bill.text, 'account_id': account_id,
        'funding_origin': origin, 'evidence': evidence,
    }
    return result('RESOLVED', 'EXPLICIT_SINGLE_BILL_PAYMENT', reads=parser.reads, permissions=[permission])
