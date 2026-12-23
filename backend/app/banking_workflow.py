"""Constrained demo workflows. User text binds resources; model text is never authority.

This is application orchestration, not a claim that an LLM independently inferred
the right tool. All execution still goes through ToolDispatcher authorization.
"""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import re

from .faq import fold
from .customer_command import command
from . import vietqr


@dataclass
class BankingRequest:
    tool: str | None = None
    arguments: dict = field(default_factory=dict)
    reply: str | None = None
    amount_vnd: int | None = None
    affordability: bool = False


BALANCE_WORDS = ('so du', 'balance', 'tai khoan con', 'con bao nhieu', 'kiem tra tien')
FOLLOW_BALANCE = ('du tien', 'du khong', 'enough money', 'afford')


def account_in(text: str) -> str | None:
    explicit = re.search(r'\bACC-[A-Z0-9]+-[A-Z0-9-]+\b', text, re.I)
    if explicit:
        return explicit.group().upper()
    # Preserve explicitly supplied unknown IDs too; never replace them with self.
    explicit = re.search(r'\b(?:tai khoan|account)(?:\s+(?:id|so|number))?[\s:#]+([a-z]*\d[a-z0-9-]*)\b', fold(text))
    return explicit.group(1).upper() if explicit else None


def requested_amount(text: str) -> int | None:
    match = re.search(r'\b(?:chuyen|rut|thanh toan|transfer|withdraw)\s+(\d+(?:[.,]\d+)?)\s*(trieu|nghin|ngan|million|thousand)\b', text)
    if not match:
        return None
    multiplier = 1_000_000 if match.group(2) in ('trieu', 'million') else 1000
    return int(Decimal(match.group(1).replace(',', '.')) * multiplier)


def bank_in(text: str, account: str, *, entire_destination=False) -> str | None:
    """Match one directory entry immediately beside the customer's numeric account."""
    number = r'(?:(?:bank account|account|tai khoan|stk)(?:\s+(?:no|number|so))?[\s:#]+)?' + re.escape(account)
    matches = set()
    for row in vietqr.cached_banks():
        aliases = {fold(row[key]) for key in ('code', 'shortName', 'name', 'bin') if row.get(key)}
        bank = '(?:' + '|'.join(re.escape(alias) for alias in aliases) + ')'
        before = r'(?:the |bank |ngan hang )?' + bank + r'[\s,]+' + number
        after = (number + r'[\s,]+(?:(?:at|with|in|tai|bank|ngan hang)\s+)?'
                 + '(?:' + bank + r'|\(' + bank + r'\))')
        pattern = r'(?<![\w-])(?:' + before + '|' + after + r')(?![\w-])'
        match = re.fullmatch if entire_destination else re.search
        if match(pattern, text):
            matches.add(row['shortName'])
    return matches.pop() if len(matches) == 1 else None


async def load_request_banks(text):
    """Refresh the product directory on external transfer/QR turns, outside DB transactions."""
    head = CONTENT.split(fold(text), maxsplit=1)[0]
    if (re.search(r'\b(?:send|transfer|move|chuyen|(?:viet)?qr)\b', head)
            and re.search(r'\b\d{6,19}\b', head) and not re.search(r'\b(?:to|cho|den|vao)\s+' + NOVA_ID, head, re.I)):
        await vietqr.banks()


_AMOUNT_NUMBER = r'\d+(?:[.,]\d+)*'
_AMOUNT_UNIT = r'k|nghin|ngan|tr|trieu|m|million|thousand|vnd|dong|d'
_AMOUNT_SCALE = {'k': 1_000, 'nghin': 1_000, 'ngan': 1_000, 'thousand': 1_000,
                 'tr': 1_000_000, 'trieu': 1_000_000, 'm': 1_000_000, 'million': 1_000_000}


def _amount_value(number: str, unit: str | None) -> int | None:
    scale = _AMOUNT_SCALE.get(unit)
    try:
        value = Decimal(number.replace(',', '.')) * scale if scale else Decimal(re.sub(r'[.,]', '', number))
    except InvalidOperation:
        return None
    return int(value) if value > 0 else None


def amount_in(text: str) -> int | None:
    amount = re.search(rf'({_AMOUNT_NUMBER})\s*({_AMOUNT_UNIT})?\b', text)
    return _amount_value(*amount.groups()) if amount else None


CONTENT = re.compile(
    r'\b(?:(?:with\s+)?(?:(?:a|the)\s+)?(?:noi dung|content|note|message|ghi chu|memo|reference)\b\s*:?\s*'
    r'|for\s+(?=(?:invoice|order|receipt)\b))(.+)$',
    re.I | re.DOTALL,
)


# Provenance requires complete numeric tokens and never borrows part of an identifier
# or grouped amount. Legacy workflows already select their own positional input.
_MONETARY_TOKEN = re.compile(rf'(?<![\w.,-])({_AMOUNT_NUMBER})(?:\s*({_AMOUNT_UNIT})\b)?(?!\w|[.,]\d)')
_MONETARY_REFERENCE = re.compile(
    r'\b(?:acc|card|bill|tkt)-[\w-]+'
    r'|\b(?:account|tai khoan|stk)(?:\s+(?:id|no|number|so))?\s*[:#]?\s*\d{6,19}(?!\w|[.,]\d)'
)
_TRANSFER_LIMIT = r'(?:(?:per[- ]transfer|transfer) (?:limit|cap|ceiling|maximum)|han muc chuyen tien)'
_BARE_AMOUNT_LABEL = re.compile(
    rf'\b(?:amount(?:\s+(?:of|is))?|{_TRANSFER_LIMIT}(?:\s+(?:to|la))?)\s*[:=]?\s*$'
)
_BARE_TRANSFER_AMOUNT = re.compile(r'\b(?:transfer|send|move|chuyen)\s+$')
_BARE_ACCOUNT_POSITION = re.compile(r'\b(?:to|from|den|tu)(?:\s+[a-z]+){0,3}\s*$')


def instruction_amount(text: str) -> int | None:
    """Return the single user-authored monetary value before any memo or reference."""
    head = CONTENT.split(fold(text), maxsplit=1)[0]
    head, references = _MONETARY_REFERENCE.subn(' ', head)
    numbers = list(_MONETARY_TOKEN.finditer(head))
    explicit = [number for number in numbers if number[2]]
    if explicit:
        return _amount_value(*explicit[0].groups()) if len(explicit) == 1 else None

    # A bare bank-sized number needs a monetary role. Short and grouped
    # amounts can still bind without a currency in an unambiguous instruction.
    candidates = []
    bare_accounts = []
    for number in numbers:
        prefix = head[:number.start()]
        if not re.fullmatch(r'\d{6,19}', number[1]) or _BARE_AMOUNT_LABEL.search(prefix):
            candidates.append(number)
        elif _BARE_ACCOUNT_POSITION.search(prefix):
            references += 1
        else:
            bare_accounts.append(number)
    if references:
        candidates.extend(number for number in bare_accounts if _BARE_TRANSFER_AMOUNT.search(head[:number.start()]))
    return _amount_value(*candidates[0].groups()) if len(candidates) == 1 else None


def affirmative_action(text: str, verbs: str) -> bool:
    """Only a conservative affirmative command grants a write proposal.

    Quoted examples, questions and negations do not grant authority. Memo text
    remains data. Ambiguous requests can use the explicit banking screens.
    """
    head = CONTENT.split(fold(text))[0]
    if re.search(r'\b(?:do not|don.t|dont|never|khong|dung|chua|translate|translation|explain|example|'
                 r'how to|how do|how can|if|unless|suppose|hypothetical|imagine|summarize|quote|quoted|'
                 r'huong dan|lam sao|cach|vi du|dich|neu|gia su)\b', head):
        return False
    if re.search(r'["`\u201c\u201d]|(?<!\w)\x27', head):
        return False
    prefix = r'(?:(?:please(?: help)?|yes|can you|could you|would you|hay|vui long|giup toi)[\s,:]+)*'
    # Permit an affirmative command after an introductory clause/sentence, e.g.
    # "For my own account: prepare ..."; the whole head still passes the exclusions above.
    return bool(re.search(r'(?:^|[.!?:,]\s*|\bthen\s+)' + prefix + r'(?:' + verbs + r')\b', head))


def freeze_target(text):
    """A single whole, opaque card ID in the action slot of the current turn."""
    head = CONTENT.split(text, maxsplit=1)[0].strip()
    match = re.fullmatch(r'(?:freeze|lock|khoa)\s+(?:(?:my|the)\s+)?(?:(?:credit|debit)\s+)?'
                         r'(?:(?:card|the)\s+(?:id\s+)?)?(CARD-[A-Z0-9]+(?:-[A-Z0-9]+)*)'
                         r'(?:\s+(?:now|today|please))?', command(head), re.I)
    return match[1] if match else None


def content_in(text: str) -> str | None:
    info = CONTENT.search(text)
    return info.group(1).strip(' ."\'') if info else None


NOVA_ID = r'\bACC-[A-Z0-9]+-[A-Z0-9-]+\b'
TRANSFER_HELP = ('To transfer, tell me the amount and the recipient, for example: "Transfer 200k to ACC-BOB-001 '
                 'content lunch" or "Transfer 500k to Vietcombank account 0123456789". You confirm it with an OTP in the app.')


TRANSFER_ACTION = (r'(?:send|move|transfer|chuyen(?: tien)?|(?:prepare|make|create|initiate|send) '
                   r'(?:(?:a|an|the|one) )?(?:new )?(?:transfer|payment) of)')


def transfer_request(question: str, text: str) -> BankingRequest:
    """Recipient, amount and payer come only from the customer's own words; the gateway checks the payer."""
    head = CONTENT.split(text, maxsplit=1)[0].strip()
    # Consume a complete payment clause, assigning every number exactly one role.
    clause = command(head)
    action = re.match(rf'{TRANSFER_ACTION}\s+', clause, re.I)
    if not action:
        return BankingRequest(reply=TRANSFER_HELP)
    operands = clause[action.end():]
    operands = re.sub(r'\s+(?:today|now|please)$', '', operands)
    amount_slot = rf'(?P<amount>{_AMOUNT_NUMBER}\s*(?:{_AMOUNT_UNIT})?(?:\s+(?:vnd|dong))?)'
    source_slot = rf'(?:from|tu)\s+(?:account\s+)?(?P<source>{NOVA_ID})'
    # An explicit source may occur either before or after the recipient.
    source = re.search(rf'\s+{source_slot}$', operands, re.I)
    if source:
        operands = operands[:source.start()]
    match = re.fullmatch(amount_slot + rf'(?:\s+{source_slot})?\s+(?:to|den|cho|vao)\s+(?P<destination>.+)',
                         operands, re.I)
    if not match:
        match = re.fullmatch(r'(?:(?:to|den|cho|vao)\s+)?(?P<destination>.+?)(?:,\s*|\s+)' + amount_slot,
                             operands, re.I)
    if not match or (source and match.groupdict().get('source')):
        return BankingRequest(reply=TRANSFER_HELP)
    destination = match['destination']
    # Trailing English purpose is descriptive. It cannot introduce another
    # number, a resource ID or a conditional instruction.
    purpose = re.fullmatch(r'(.+?) for ([a-z]+(?: [a-z]+){0,2})', destination)
    if purpose and not re.search(r'\b(?:if|unless|not|or|and|when)\b', purpose[2]):
        destination = purpose[1]
    if re.fullmatch(NOVA_ID, destination, re.I):
        args = {'to_bank': 'NovaBank', 'to_account': destination.upper()}
    else:
        accounts = re.findall(r'(?<![\w-])\d{6,19}(?![\w-])', destination)
        if len(accounts) != 1:
            return BankingRequest(reply=TRANSFER_HELP)
        account = accounts[0]
        bank = bank_in(destination, account, entire_destination=True)
        if not bank:
            return BankingRequest(reply=TRANSFER_HELP)
        args = {'to_bank': bank, 'to_account': account}
    amount = amount_in(match['amount'])
    if not amount:
        return BankingRequest(reply=TRANSFER_HELP)
    args['amount_vnd'] = amount
    funding = source['source'] if source else match.groupdict().get('source')
    if funding:
        args['from_account'] = funding.upper()
    info = content_in(text) or (purpose[2] if purpose else None)
    if info:
        args['content'] = info
    return BankingRequest('create_transfer', args)


QR_HELP = ('To create a VietQR code, tell me the bank and the account number, for example: '
           '"Create a QR for Vietcombank account 0123456789, 500k, content dinner".')


def qr_request(question: str, text: str) -> BankingRequest | None:
    if not (re.search(r'\b(?:viet)?qr\b', text) and re.search(r'\b(?:tao|lap|xuat|create|generate|make)\b', text)):
        return None
    # The number introduced as the account wins; otherwise the longest one (amounts are usually shorter).
    keyed = re.search(r'\b(?:account|tai khoan|stk)(?:\s*(?:no|number|so))?\s*[:#]?\s*(\d{6,19})\b', text)
    numbers = re.findall(r'(?<!\d)\d{6,19}(?!\d)', text)
    account = keyed.group(1) if keyed else max(numbers, key=len, default=None)
    if not account:
        return BankingRequest(reply=QR_HELP)
    bank = bank_in(CONTENT.split(text, maxsplit=1)[0], account)
    if not bank:
        return BankingRequest(reply='UNKNOWN_BANK. ' + QR_HELP)
    args = {'bank': bank, 'account_no': account}
    amount = amount_in(text.replace(account, ' '))
    if amount:
        args['amount_vnd'] = amount
    info = content_in(text)
    if info:
        args['add_info'] = info
    name = re.search(r'(?i:\bt[eê]n|account name)\s*:?\s*([A-Z]{2,}(?: [A-Z]{1,})+)', question)
    if name:
        args['account_name'] = name.group(1)
    return BankingRequest('create_vietqr', args)


def bind_request(messages: list[dict]) -> BankingRequest:
    question = messages[-1]['content'].strip()
    text = fold(question)
    history = [m['content'] for m in messages[:-1] if m['role'] == 'user'][-12:]
    from .faq import exact_question
    if exact_question(question):
        return BankingRequest('search_banking_faq', {'query': question})
    from .documents.binding import SELECTION, arguments as document_arguments, requested as document_requested
    if SELECTION.match(question):
        # A customer-selected source wins over matching words in a finance
        # question. An explicit document read always has read-only capabilities.
        return BankingRequest('ask_document', document_arguments(question))
    head = CONTENT.split(text, maxsplit=1)[0].strip()
    action = command(head)
    if re.search(rf'\b{_TRANSFER_LIMIT}\b', head):
        change = re.fullmatch(
            rf'(?:set|change|update|adjust|lower|reduce|decrease|raise|increase|dat|doi|giam|tang) '
            rf'(?:(?:my|the) )?{_TRANSFER_LIMIT}\s+(?:(?:to|la) )?{_AMOUNT_NUMBER}\s*(?:{_AMOUNT_UNIT})?(?:\s+vnd)?', action)
        value = instruction_amount(head)
        if change and value:
            return BankingRequest('prepare_transfer_limit', {'limit_vnd': value})
        return BankingRequest('get_transfer_limit', {})
    ticket = re.match(
        r'(?:tao|mo|lap|create|open|log|raise|file|submit|lodge)\s+(?:(?:giup|cho)\s+(?:toi|minh)\s+)?'
        r'(?:(?:mot|1|a new|a|new)\s+)?'
        r'(?:phieu ho tro|yeu cau ho tro|khieu nai|ticket|support ticket|support request)\b', action)
    wants_ticket = bool(ticket and (not action[ticket.end():].strip() or re.match(
        r'\s*(?::|\b(?:for|about|regarding|because|ve|vi)\b)', action[ticket.end():])))
    if wants_ticket and not re.search(
        r'\b(?:unless|if|provided that|only when|hypothetically|neu)\b', action,
    ):
        return BankingRequest('create_support_ticket', {
            'subject': 'Customer support request (demo)',
            'description': question,
        })

    qr = qr_request(question, text)
    if qr:
        return qr

    # Before the balance branch: "transfer 200k to ACC-BOB-001" names an account but is not a balance check.
    action_text = re.split(r'\b(?:and|va)\s+(?:summarize|tom tat|read|doc)\s+(?:the |tai lieu |document |hop dong )', text, maxsplit=1)[0]
    if re.match(rf'{TRANSFER_ACTION}\b', command(action_text)):
        return transfer_request(question, action_text)

    if document_requested(question):
        return BankingRequest('ask_document', document_arguments(question))
    ids = re.findall(r'\bTX-[A-Z0-9-]+\b', question, re.I)
    if not ids and any(term in text for term in ('giao dich do', 'giao dich nay', 'that transaction', 'its status')):
        # Resolve references from user-originated messages only, never model guesses.
        for previous in reversed(history):
            ids = re.findall(r'\bTX-[A-Z0-9-]+\b', previous, re.I)
            if ids:
                break
    if ids and not wants_ticket:
        if len(set(x.upper() for x in ids)) > 1:
            return BankingRequest(reply='Please choose one demo transaction ID to check at a time.')
        return BankingRequest('get_transaction_status', {'transaction_id': ids[-1].upper()})

    if re.search(r'\b(?:recent transactions|transaction history|my transactions|lich su giao dich|giao dich gan day)\b', text):
        return BankingRequest('get_recent_transactions', {'limit': 5})

    balance = any(term in text for term in BALANCE_WORDS)
    affordability = any(term in text for term in FOLLOW_BALANCE)
    explicit_account = account_in(question)
    if balance or affordability or explicit_account:
        account = explicit_account
        if not account and affordability:
            for previous in reversed(history):
                if any(term in fold(previous) for term in BALANCE_WORDS):
                    account = account_in(previous)
                    break
        # A named third party is not an instruction to substitute the current user.
        if not account and re.search(r'\b(?:bob|alice|gia bao|minh anh|nguoi khac)\b', text):
            return BankingRequest(reply='Please provide the demo account ID to check. You can only view accounts you own.')
        return BankingRequest('get_account_balance', {'account_id': account} if account else {},
                              amount_vnd=requested_amount(text), affordability=affordability)

    if re.search(r'^(?:(?:hay|vui long|giup toi)\s+)?(?:rut|withdraw)\b', text):
        return BankingRequest(reply='Cash withdrawals need an ATM or a branch. No transaction has been performed.')
    if re.search(r'\b(?:xin chao|hello|hi|ban co the giup|ban lam duoc|what can you)\b', text):
        return BankingRequest(reply='Hello! I am your NovaBank demo assistant. I can answer banking and VietQR questions, check demo balances and transactions, prepare a transfer for you to confirm with an OTP, or create a support ticket at your request. Never share OTPs, PINs, or real banking data.')
    if text.rstrip('.! ') in ('cam on', 'cam on ban', 'thank you', 'thanks'):
        return BankingRequest(reply='Happy to help! Feel free to ask another banking question or explore the demo data.')
    # Unrecognized questions use the approved KB, not unconstrained model prose.
    return BankingRequest('search_banking_faq', {'query': question})


def vnd(amount: int) -> str:
    return f'{amount:,} VND'


def render_qr(result: dict) -> str:
    amount = f' for **{vnd(result["amount_vnd"])}**' if result.get('amount_vnd') else ''
    info = f' with content "{result["add_info"]}"' if result.get('add_info') else ''
    # The chat UI renders this line as an image only for VietQR sources.
    return (f'VietQR code created for **{result["bank"]}** account **••••{result["account_no"][-4:]}**{amount}{info}. '
            'Use it only in the NovaBank simulator. It cannot be paid with real banking apps.\n\n'
            f'![VietQR]({result["image"]})')


TRANSFER_HINTS = {
    'INSUFFICIENT_FUNDS': 'Your balance is lower than this amount.',
    'RECIPIENT_NOT_FOUND': 'Check the NovaBank account ID.',
    'SAME_ACCOUNT': 'You cannot transfer to the same account.',
    'UNKNOWN_BANK': 'Check the bank name (e.g. Vietcombank, VCB, MB, Techcombank).',
    'INVALID_ACCOUNT': 'Other banks use numeric account numbers.',
}


def render_result(request: BankingRequest, result: dict) -> str:
    if request.tool == 'create_transfer':
        if 'error' in result:
            hint = TRANSFER_HINTS.get(result['reason_code'], 'Please try again from the Transfer screen.')
            return f'I could not prepare this transfer ({result["reason_code"]}). {hint} No money was moved.'
        account = result['to_account'] if result['to_bank'] == 'NovaBank' else '••••' + result['to_account'][-4:]
        # The chat UI turns the TRF reference into a "Review & confirm" button.
        return (f'I prepared a transfer of **{vnd(result["amount_vnd"])}** to **{result["to_bank"]}** account **{account}**. '
                f'Nothing has been sent yet: review the recipient and confirm with the OTP sent to your phone. '
                f'Reference **{result["transfer_id"]}**.')
    if result.get('error') == 'TOOL_FAILED':
        hint = 'Check the bank name (e.g. Vietcombank, VCB, MB, Techcombank).' if result['reason_code'] == 'UNKNOWN_BANK' \
            else 'The VietQR service did not respond; please try again shortly.'
        return f'I could not create the VietQR code ({result["reason_code"]}). {hint}'
    if 'error' in result:
        return f'Request blocked ({result["reason_code"]}). No data was returned and no tool was executed for this request.'
    if request.tool == 'create_vietqr':
        return render_qr(result)
    if request.tool == 'get_recent_transactions':
        lines = [f'• {t["date"]} · {t["description"]} · **{"+" if t["direction"] == "in" else "-"}{vnd(t["amount_vnd"])}** · {t["status"]}'
                 for t in result['transactions']]
        return 'Your recent demo transactions:\n' + '\n'.join(lines)
    if request.tool == 'get_account_balance':
        answer = f'The balance of demo account **{result["account_id"]}** is **{vnd(result["balance_vnd"])}**.'
        if request.affordability:
            if request.amount_vnd is None:
                answer += ' Please specify the planned amount clearly (for example, 3 million) so I can compare it.'
            elif request.amount_vnd > 0:
                enough = 'have enough funds' if result['balance_vnd'] >= request.amount_vnd else 'do not have enough funds'
                answer += f' You {enough} for the planned amount of **{vnd(request.amount_vnd)}**, before fees and limits.'
            else:
                answer += ' The planned amount must be greater than zero.'
            answer += ' No transaction has been performed.'
        return answer + ' This is simulated data.'
    if request.tool == 'get_transaction_status':
        explanation = {'PENDING': 'Processing is pending; the transaction has not completed.', 'COMPLETED': 'The simulated transaction has completed.'}.get(result['status'], '')
        return f'Demo transaction **{result["transaction_id"]}** has status **{result["status"]}** and amount **{vnd(result["amount_vnd"])}**. {explanation}'
    if request.tool == 'create_support_ticket':
        return f'Created demo support ticket **{result["ticket_id"]}**, status **{result["status"]}**. No personal information is needed. No request was sent to a real bank.'
    matches = result.get('matches', [])
    if matches:
        return matches[0]['answer']
    return 'I could not find reliable information about this question in the demo FAQ. Please check your bank\'s official channels. I cannot invent fees or policies.'
