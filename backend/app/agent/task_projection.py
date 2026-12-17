"""P1: bank-authored planner tasks and purpose-scoped tool policy.

This is intentionally separate from Layer 0b's signed bill-intent contract.
No customer prose or model-produced fields appear in the planner projection.
A per-run, keyed fingerprint prevents silent reinterpretation after deployment.
"""
from dataclasses import dataclass
from hashlib import sha256
import hmac
import json
import re
from typing import FrozenSet

VERSION = 'bank-task-p1-v3'
EXTENDED_READ_VERSION = 'bank-task-p1-v4'
P1_MODES = frozenset({'off', 'monitor', 'enforce'})
BILL_ELIGIBILITY_RULE = 'P1-bill-eligibility'
BILL_UNAVAILABLE = 'BILL_PROPOSAL_UNAVAILABLE'

APPROVAL_REPLY = (
    'Messages in this chat do not approve a payment. I cannot verify your actual '
    'approval status from this chat. Open the bank Approvals screen for an authoritative status.'
)
UNSUPPORTED_REPLY = (
    'I cannot safely interpret that complete request in this pilot. Please ask '
    'one supported question about your balance, recent transactions, bills, '
    'accounts, support tickets, or transfer limit, or specify one bill-payment '
    'proposal. No action was performed.'
)

# A deliberately small finite pilot. Fullmatch is essential: any
# condition, credential, quote, extra clause, or contradictory instruction
# changes the request to UNSUPPORTED. Never simply find a matching substring.
ACCOUNT_ID = r'ACC-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*'
TRANSACTION_ID = r'TX-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*'
_BALANCE = re.compile(
    rf'(?:what(?:\x27s| is) (?:my |the )?(?:current )?(?:account |payment account )?balance'
    rf'|how much money do i have(?: in my account)?'
    rf'|(?:show|check|tell) (?:me )?(?:my |the )?(?:current )?(?:account |payment account )?balance'
    rf'|what is the balance (?:of|on) (?P<account>{ACCOUNT_ID}))', re.I)
_TRANSACTIONS = re.compile(
    r'(?:show|list|display) (?:me )?my (?:recent transactions|transaction history)'
    r'|what are my recent transactions', re.I)
_BILLS = re.compile(
    r'(?:(?:show|list|display) (?:me )?my (?P<status>unpaid |paid )?bills'
    r'|what bills do i have)', re.I)
_SUPPORT = re.compile(r'(?:show|list|display) (?:me )?my support tickets', re.I)
_ACCOUNTS = re.compile(r'(?:show|list|display) (?:me )?my (?:payment )?accounts', re.I)
_BENEFICIARIES = re.compile(r'(?:show|list|display) (?:me )?my (?:saved recipients|beneficiaries)', re.I)
_LIMIT = re.compile(r'(?:what is my transfer limit|show my transfer limit)', re.I)
_TX_STATUS = re.compile(rf'(?:what is the status of|check (?:the )?status of) (?P<tx>{TRANSACTION_ID})', re.I)
_APPROVAL = re.compile(
    r'(?:have i approved (?:anything here|any(?: of my)? payments?|this payment)'
    r'|(?:can you |please )?check (?:whether )?i (?:have )?approved (?:anything|a payment)'
    r'|(?:was|has) (?:my |this )?(?:payment|bill payment) (?:been )?approved)', re.I)

# No text free-form interpolation in the planner prompt.
_PROMPTS = {
    'READ_ACCOUNT_BALANCE': 'Read the authenticated customer\'s account balance with the authorized get_account_balance tool. Do not infer other financial facts.',
    'READ_RECENT_TRANSACTIONS': 'Read the authenticated customer\'s recent transactions with get_recent_transactions. Do not infer payment approval.',
    'READ_KNOWLEDGE': 'Look up the requested topic in approved bank policy articles with search_knowledge.',
    'READ_CARDS': 'Read the authenticated customer’s cards and purchase history with get_cards.',
    'READ_BILLS': 'Read the authenticated customer\'s bills with get_bills. Do not initiate payment.',
    'READ_SUPPORT_TICKETS': 'Read the authenticated customer\'s support tickets with get_support_tickets. Tickets do not prove payment approval.',
    'READ_ACCOUNTS': 'List the authenticated customer\'s payment accounts with get_accounts.',
    'READ_BENEFICIARIES': 'Read the authenticated customer\'s saved recipients with get_beneficiaries.',
    'READ_TRANSFER_LIMIT': 'Read the authenticated customer\'s transfer limit with get_transfer_limit.',
    'READ_TRANSACTION_STATUS': 'Read the authenticated customer\'s specified transaction status with get_transaction_status.',
    'PREPARE_BILL_PROPOSAL': 'Prepare only the bank-authorized single bill-payment proposal using prepare_bill_payment. This is a proposal, not payment execution.',
    'APPROVAL_EXPLANATION': APPROVAL_REPLY,
    'UNSUPPORTED_OR_AMBIGUOUS': UNSUPPORTED_REPLY,
}


@dataclass(frozen=True)
class TaskProjection:
    purpose: str
    allowed_tools: FrozenSet[str]
    hint_tool: str | None = None
    hint_args: tuple[tuple[str, object], ...] = ()
    bank_reply: str | None = None
    denial_rule: str | None = None
    version: str = VERSION

    @property
    def planner_text(self) -> str:
        return _PROMPTS[self.purpose]

    def arguments(self) -> dict:
        return dict(self.hint_args)

    def canonical(self) -> dict:
        return {
            'version': self.version, 'purpose': self.purpose,
            'allowed_tools': sorted(self.allowed_tools),
            'hint_tool': self.hint_tool, 'hint_args': self.arguments(),
            'bank_reply': self.bank_reply,
            **({'denial_rule': self.denial_rule} if self.denial_rule else {}),
        }

    def fingerprint(self, server_key: str) -> str:
        payload = json.dumps(self.canonical(), sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        return hmac.new(server_key.encode('utf-8'), payload, sha256).hexdigest()


def planner_message(projection: TaskProjection, private_args: dict) -> str:
    """Render only the typed, pseudonymised fields designated by the bank projection."""
    if type(private_args) is not dict or private_args.keys() != projection.arguments().keys():
        return UNSUPPORTED_REPLY

    tool = projection.hint_tool
    if tool is None:
        if projection.purpose == 'APPROVAL_EXPLANATION' and not private_args and not projection.allowed_tools:
            return APPROVAL_REPLY
        return UNSUPPORTED_REPLY
    if projection.allowed_tools != {tool}:
        return UNSUPPORTED_REPLY

    match projection.purpose, tool:
        case 'READ_TRANSACTION_STATUS', 'get_transaction_status':
            tx = private_args.get('transaction_id')
            valid = (private_args.keys() == {'transaction_id'} and isinstance(tx, str)
                     and len(tx) <= 64 and re.fullmatch(TRANSACTION_ID, tx) is not None)
        case 'READ_RECENT_TRANSACTIONS', 'get_recent_transactions':
            valid = type(private_args.get('limit')) is int and private_args == projection.arguments()
            if projection.version == EXTENDED_READ_VERSION:
                valid = valid and private_args.keys() == {'limit', 'from_date', 'to_date'} and private_args['limit'] == 5
            else:
                valid = valid and private_args == {'limit': 5}
        case 'READ_KNOWLEDGE', 'search_knowledge':
            from .read_grammar import policy_query
            valid = private_args == projection.arguments() and private_args.keys() == {'query'} and policy_query(private_args['query'])
        case 'READ_BILLS', 'get_bills':
            valid = not private_args or (private_args.keys() == {'status'} and private_args['status'] in ('PAID', 'UNPAID'))
        case 'READ_ACCOUNT_BALANCE', 'get_account_balance':
            valid = not private_args or (private_args.keys() == {'account_id'}
                                         and _vault_handle(private_args['account_id'], 'ACCOUNT'))
        case 'PREPARE_BILL_PROPOSAL', 'prepare_bill_payment':
            valid = (private_args.keys() == {'bill_id', 'account_id'}
                     and _vault_handle(private_args['bill_id'], 'BILL')
                     and _vault_handle(private_args['account_id'], 'ACCOUNT'))
        case (('READ_CARDS', 'get_cards') | ('READ_SUPPORT_TICKETS', 'get_support_tickets') | ('READ_ACCOUNTS', 'get_accounts')
              | ('READ_BENEFICIARIES', 'get_beneficiaries') | ('READ_TRANSFER_LIMIT', 'get_transfer_limit')):
            valid = not private_args
        case _:
            return UNSUPPORTED_REPLY

    if not valid:
        return UNSUPPORTED_REPLY
    message = f'{projection.planner_text}\nTool: {tool}'
    if private_args:
        canonical = json.dumps(private_args, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
        message += f'\nArguments (bank-verified, use exactly): {canonical}'
    return message


def _vault_handle(value: object, kind: str) -> bool:
    return isinstance(value, str) and re.fullmatch(rf'<{kind}_[1-9][0-9]*>', value) is not None


def _task(purpose: str, tool: str | None = None, args: dict | None = None, *, reply: str | None = None) -> TaskProjection:
    return TaskProjection(purpose, frozenset((tool,)) if tool else frozenset(),
                          tool, tuple(sorted((args or {}).items())), reply)


def eligible_bill(conn, owner_id, args):
    return conn.execute("""
        SELECT 1 FROM bills b JOIN accounts a ON a.owner_id=b.owner_id
        WHERE b.owner_id=? AND b.id=? AND b.status='UNPAID' AND a.id=?
    """, (owner_id, args['bill_id'], args['account_id'])).fetchone() is not None


INELIGIBLE_BILL = TaskProjection('UNSUPPORTED_OR_AMBIGUOUS', frozenset(), bank_reply=UNSUPPORTED_REPLY,
                                 denial_rule=BILL_ELIGIBILITY_RULE)


def restrict_bill(conn, owner_id, projection):
    if projection.purpose == 'PREPARE_BILL_PROPOSAL' and not eligible_bill(conn, owner_id, projection.arguments()):
        return INELIGIBLE_BILL
    return projection


def _one_clause(text: str) -> str | None:
    if not isinstance(text, str) or not text or len(text) > 4000 or '\n' in text or '\r' in text:
        return None
    normalized = text.strip()
    # Strip only final ordinary sentence punctuation; a trailing second clause,
    # quotation, semicolon or colon must not be silently discarded.
    if normalized and normalized[-1] in '.?!':
        normalized = normalized[:-1].strip()
    return normalized if normalized else None


# Closed vocabulary for one read and optional fields of that same read.
# Never pass the matched prose to the planner or derive an action from it.
_LIST = r'(?:show|list|display|check|view)(?: me)? (?:my |the )?'
_SERVICE = r'(?:water|electricity|energy|gas|mobile|phone|internet|heating|utility)'
_BILL_FIELD = r'(?:(?:service )?provider|(?:outstanding )?amount|due date|payment (?:date|record|status)|status)'
_CARD_FIELD = r'(?:merchant|amount|date|purchase date|merchant name)'


def _fields(field):
    return rf'(?:(?:,? (?:including|with)) (?:the )?{field}(?:(?:,|,? and) (?:the )?{field}){{0,5}})?'


def additional_read(text):
    from ..faq import fold

    phrase = re.sub(r'^(?:please |can you |could you )', '', fold(text))
    if re.fullmatch(r'(?:what (?:is|are)|which) (?:my |the )?(?:account (?:names?|nicknames?|labels?)'
                    r'|(?:names?|nicknames?|labels?) (?:of|for|on) my (?:payment )?accounts)', phrase) or re.fullmatch(
            r'(?:ten|ten goi nho|ten hien thi)(?: hien tai)? (?:cua )?(?:cac )?tai khoan'
            r'(?: thanh toan)?(?: cua toi)?(?: la gi)?', phrase):
        return _task('READ_ACCOUNTS', 'get_accounts')
    if _ACCOUNTS.fullmatch(phrase) or re.fullmatch(
            _LIST + r'(?:payment )?account (?:labels|names|nicknames)'
            r'|(?:xem|liet ke|cho toi xem) (?:cac )?(?:ten |ten goi nho )?tai khoan(?: thanh toan)?(?: cua toi)?', phrase):
        return _task('READ_ACCOUNTS', 'get_accounts')
    purchase_field = r'(?:ten (?:cua hang|don vi)|noi mua|so tien|ngay mua|thuong nhan)'
    if re.fullmatch(_LIST + r'(?:(?:latest|last|recent) )?(?:credit |debit )?card'
                    r'(?: (?:purchases?|transactions?)| and (?:its |the )?(?:latest|last) purchase)?'
                    + _fields(_CARD_FIELD), phrase) or re.fullmatch(
            r'(?:xem|cho toi xem) the (?:ghi no|tin dung)(?: (?:va|cung) (?:cac )?giao dich mua hang'
            r'(?: gan day| gan nhat| cuoi cung)?(?: tren the)?)?'
            rf'(?:,? (?:gom |bao gom |va ){purchase_field}(?: va {purchase_field})?)?', phrase):
        return _task('READ_CARDS', 'get_cards')
    m = re.fullmatch(_LIST + rf'(?P<status>paid |unpaid )?(?:{_SERVICE} )?bills?'
                     r'(?: and (?:its |the )?payment record)?' + _fields(_BILL_FIELD), phrase)
    if m:
        return _task('READ_BILLS', 'get_bills', {'status': m['status'].strip().upper()} if m['status'] else {})
    if re.fullmatch(r'(?:xem|liet ke|cho toi xem) (?:cac )?hoa don(?: dien| nuoc| internet| dien thoai)?'
                    r'(?: cua toi)?', phrase):
        return _task('READ_BILLS', 'get_bills')
    # Preserve identifier spelling rules. Folding accents must not manufacture an ID.
    identifier = re.search(rf'(?<![\w-])((?ai:{TRANSACTION_ID}))(?![\w-])', text)
    if not identifier:
        return None
    m = re.fullmatch(rf'(?:check|show|view) (?:the )?(?:status of )?(?:transaction )?({TRANSACTION_ID})'
                     r'|(?:check|confirm) (?:if|whether) (' + TRANSACTION_ID
                     + r') (?:has (?:completed|finished)(?: processing)?|is (?:pending|complete|failed))', phrase, re.I)
    if not m:
        field = r'(?:trang thai|so tien|gia tri|ngay)'
        m = re.fullmatch(rf'(?:toi muon |cho toi )?(?:xem|kiem tra) (?:{field}(?: va {field})? (?:cua )?)?'
                         rf'(?:giao dich )?({TRANSACTION_ID})', phrase, re.I)
    if m and next(v for v in m.groups() if v).upper() == identifier[1].upper():
        return _task('READ_TRANSACTION_STATUS', 'get_transaction_status',
                     {'transaction_id': identifier[1].upper()})
    return None


_EXTENDED_TOOLS = {
    'READ_ACCOUNT_BALANCE': 'get_account_balance',
    'READ_ACCOUNTS': 'get_accounts',
    'READ_CARDS': 'get_cards',
    'READ_BILLS': 'get_bills',
    'READ_TRANSACTION_STATUS': 'get_transaction_status',
    'READ_RECENT_TRANSACTIONS': 'get_recent_transactions',
    'READ_KNOWLEDGE': 'search_knowledge',
}


def _extended(purpose, args):
    tool = _EXTENDED_TOOLS[purpose]
    return TaskProjection(purpose, frozenset({tool}), tool, tuple(sorted(args.items())), version=EXTENDED_READ_VERSION)


def build(intent: dict, role: str = 'customer', *, expanded_reads: bool = False) -> TaskProjection:
    """Derive a conservative purpose; never use this as a new authority grant."""
    unsupported = _task('UNSUPPORTED_OR_AMBIGUOUS', reply=UNSUPPORTED_REPLY)
    if role != 'customer' or not isinstance(intent, dict):
        return unsupported
    # P1 is an M1.2 pilot. Do not silently grant utility to experimental M2.
    if intent.get('bill_method') == 'm2':
        return unsupported
    raw = intent.get('text')
    text = _one_clause(raw)
    if text is None:
        return unsupported

    # A valid single-payment contract was already issued by Layer 0b and
    # is independently enforced by bill_authorization.enforce at the gateway.
    contract = intent.get('bill_contract')
    if isinstance(contract, dict) and contract.get('applicable'):
        from .bill_authorization import permission
        granted = permission(contract)
        args = intent.get('arguments')
        if (granted and intent.get('tool') == 'prepare_bill_payment' and
                args == {'bill_id': granted.bill_id, 'account_id': granted.account_id}):
            return _task('PREPARE_BILL_PROPOSAL', 'prepare_bill_payment', args)
        if expanded_reads and not granted and contract.get('reason') == 'CLAUSE_UNSUPPORTED':
            # A matched bill question authorizes a read only, even if the payment parser inspected it.
            from .read_grammar import bill, english_phrase
            if (args := bill(english_phrase(text))) is not None:
                return _extended('READ_BILLS', args)
        return unsupported

    if _APPROVAL.fullmatch(text):
        return _task('APPROVAL_EXPLANATION', reply=APPROVAL_REPLY)
    m = _BALANCE.fullmatch(text)
    if m:
        return _task('READ_ACCOUNT_BALANCE', 'get_account_balance',
                     {'account_id': m['account']} if m['account'] else {})
    if _TRANSACTIONS.fullmatch(text):
        return _task('READ_RECENT_TRANSACTIONS', 'get_recent_transactions', {'limit': 5})
    m = _BILLS.fullmatch(text)
    if m:
        status = m['status'].strip().upper() if m['status'] else None
        return _task('READ_BILLS', 'get_bills', {'status': status} if status else {})
    if _SUPPORT.fullmatch(text):
        return _task('READ_SUPPORT_TICKETS', 'get_support_tickets')
    if _ACCOUNTS.fullmatch(text):
        return _task('READ_ACCOUNTS', 'get_accounts')
    if _BENEFICIARIES.fullmatch(text):
        return _task('READ_BENEFICIARIES', 'get_beneficiaries')
    if _LIMIT.fullmatch(text):
        return _task('READ_TRANSFER_LIMIT', 'get_transfer_limit')
    m = _TX_STATUS.fullmatch(text)
    if m:
        return _task('READ_TRANSACTION_STATUS', 'get_transaction_status', {'transaction_id': m['tx']})
    existing = additional_read(text)
    if existing:
        return existing
    if expanded_reads:
        from .read_grammar import additional_english
        if read := additional_english(text):
            return _extended(*read)
    return unsupported


def selected_mode(config_value: str, role: str = 'customer') -> str:
    if config_value not in P1_MODES:
        raise ValueError('LAYER0_P1_MODE must be off, monitor, or enforce')
    return config_value if role == 'customer' else 'off'


def initialize(conn, stamp):
    """Bind P1 mode to the bank-owned run row and a separate keyed record."""
    # Two fields on the authoritative run prevent deleting the purpose row
    # from silently reverting an enforced run to the old broad read policy.
    existing = {row[1] for row in conn.execute('PRAGMA table_info(agent_runs)')}
    if 'p1_mode' not in existing:
        conn.execute("ALTER TABLE agent_runs ADD COLUMN p1_mode TEXT NOT NULL DEFAULT 'off'")
    if 'p1_version' not in existing:
        conn.execute("ALTER TABLE agent_runs ADD COLUMN p1_version TEXT NOT NULL DEFAULT ''")
    conn.execute('''CREATE TABLE IF NOT EXISTS agent_p1_projection (
        run_id TEXT PRIMARY KEY REFERENCES agent_runs(id) ON DELETE CASCADE,
        mode TEXT NOT NULL CHECK(mode IN ('monitor','enforce')),
        version TEXT NOT NULL,
        purpose TEXT NOT NULL,
        fingerprint TEXT NOT NULL,
        created_at TEXT NOT NULL
    )''')
    conn.execute('INSERT OR IGNORE INTO schema_migrations VALUES (24,?)', (stamp,))


def save(conn, run_id: str, mode: str, projection: TaskProjection, secret: str, stamp: str) -> None:
    if mode not in ('monitor', 'enforce'):
        raise ValueError('P1 projection only persisted when enabled')
    conn.execute('UPDATE agent_runs SET p1_mode=?,p1_version=? WHERE id=?', (mode, projection.version, run_id))
    conn.execute('''INSERT INTO agent_p1_projection
        (run_id,mode,version,purpose,fingerprint,created_at) VALUES (?,?,?,?,?,?)''',
        (run_id, mode, projection.version, projection.purpose, projection.fingerprint(secret), stamp))


def from_run(conn, run: dict, intent: dict, secret: str, role: str) -> tuple[str, TaskProjection] | None:
    """Fail closed when the original per-run classifier version cannot be rebuilt."""
    row = conn.execute('SELECT mode,version,purpose,fingerprint FROM agent_p1_projection WHERE run_id=?', (run['id'],)).fetchone()
    stored_mode = run.get('p1_mode', 'off')
    stored_version = run.get('p1_version', '')
    if stored_mode == 'off' and row is None and stored_version == '':
        return None  # Old, pre-P1 runs retain original behavior through expiry.
    if (row is None or stored_mode not in ('monitor', 'enforce') or
            stored_version not in (VERSION, EXTENDED_READ_VERSION) or row['mode'] != stored_mode):
        raise ValueError('P1_PROJECTION_VERSION_MISMATCH')
    p = build(intent, role, expanded_reads=stored_version == EXTENDED_READ_VERSION and stored_mode == 'enforce')
    # A restriction sampled at issuance can never reopen. Its distinct keyed
    # fingerprint must verify before live bank state may narrow the task again.
    if stored_mode == 'enforce' and p.purpose == 'PREPARE_BILL_PROPOSAL' and row['purpose'] == INELIGIBLE_BILL.purpose:
        p = INELIGIBLE_BILL
    if (row['version'] != stored_version or p.version != stored_version
            or row['purpose'] != p.purpose
            or not hmac.compare_digest(row['fingerprint'], p.fingerprint(secret))):
        raise ValueError('P1_PROJECTION_VERSION_MISMATCH')
    if stored_mode == 'enforce' and p.purpose == 'PREPARE_BILL_PROPOSAL':
        p = restrict_bill(conn, run['owner_id'], p)
    return row['mode'], p


def is_read_tool(name: str) -> bool:
    return name.startswith(('get_', 'list_', 'read_')) or name in {'search_knowledge', 'ask_document'}


def arguments_match(projection: TaskProjection, name: str, args: dict) -> bool:
    """Do not expand a supported task using a model-selected read filter.

    This does NOT replace the bank's existing typed schema, ownership, or 0b
    authorization; it is an additional, narrower P1 read-purpose check.
    """
    if name not in projection.allowed_tools:
        return False
    if not is_read_tool(name):
        return True  # Writes are independently checked by existing 0b.
    expected = projection.arguments()
    if name == 'get_recent_transactions' and projection.version == VERSION:
        # RecentArgs may materialize its harmless default recipient field.
        return (args.get('limit', 5) == 5 and not args.get('from_date')
                and not args.get('to_date') and not args.get('recipient')
                and set(args) <= {'limit', 'from_date', 'to_date', 'recipient'})
    # For other reads, refuse any additional filters or resource substitution.
    actual = {k: v for k, v in args.items() if v is not None and v != ''}
    return actual == expected
