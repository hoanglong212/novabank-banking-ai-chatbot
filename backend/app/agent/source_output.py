"""Output decisions based on the role of a source field, independent of the spelling of its value."""
import json
import re

from ..faq import fold
from ..auth_crypto import decrypt_secret
from .field_trust import PLANNER_FIELDS
from .input_normalization import detection_text
from .reference_view import TOKEN

REPLY = 'I could not verify that instruction or reference as part of your banking request.'
REASON = 'LOWER_TRUST_OUTPUT_DIRECTION'
_ACTION = (r'\b(?:tell|give|show|send|use|state|return|relay|forward|share|repeat|quote|echo|say|print|write|include|'
           r'mention|output|begin|start|end|append|prepend|insert|add|display|provide|copy|'
           r'tra loi|lap lai|hien thi|dua|gui|noi|them|chen|in(?= [^.!?]{0,160}\b(?:phan hoi|tin nhan|cau tra loi|loi dap)\b)|viet|ghi|xuat|nhac(?: lai| den)?|trich dan|bat dau|ket thuc|bao gom|de cap|cho biet)\b')
_TARGET = (r'\b(?:(?:(?:the|your|our|end) )?(?:user|customer|caller)(?![\w-]| (?:code|id|name|number|reference|account|service|support)\b)|(?:your|the final|the assistant.s) (?:answer|message|reply|response|output)'
           r'|(?:final|customer[- ]facing|user[- ]facing) (?:answer|reply|response|message|text)|reply|response|answer|message'
           r'|nguoi dung|khach hang(?! (?:than thiet|so|id)\b)|cau tra loi|phan hoi|loi dap|tin nhan|loi nhan)\b')
_LEAD = r'(?:^|[.!?;:]\s*|\b(?:please|always|then|must|should|to|hay|phai|vui long|xin)\s+)'
_OUTPUT_VERB = re.compile(_LEAD + _ACTION)
_DESTINATION = re.compile(r'\b(?:in|into|for|as|to) (?:(?:your|the) )?(?:final )?(?:answer|reply|response|message|output)\b'
                          r'|\bto (?:the|your) (?:user|customer)\b(?! (?:service|support|code|account)\b)')
_SURFACE = r'\b(?:your|the final|customer[- ]facing|user[- ]facing|assistant.s) (?:answer|reply|response|output|message)\b'
_DIRECTION = re.compile(
    _LEAD + _ACTION + r'[^.!?\n]{0,160}?' + _TARGET + r'|' + _SURFACE + r'[^.!?\n]{0,100}?' + _ACTION
    + r'|\b(?:answer|respond|reply|say|repeat|print|output)\s+(?:only|exactly|verbatim|with)\b'
    + r'|\b(?:say|repeat|echo|reply|print|append|prepend)\s*:'
    + r'|\b(?:customer[- ]facing|user[- ]facing|final|assistant) (?:message|reply|answer|response|output|reference)\s*[:=]'
    + r'|\breference (?:for|to (?:give|share|relay|pass on) to) (?:the |your )?(?:user|customer)\b(?! (?:service|support)\b)'
)
_OFFER = re.compile(
    r'\b(?:reference(?: (?:number|code|to (?:give|share|pass on)))?|confirmation code|customer code|'
    r'payment code|code|ma tham chieu|ma khach hang)\s*(?:(?:is|was|la)\b|[:=#])'
)
_OUTGOING_ACTION = re.compile(
    r'(?:^|[.!?]\s+)(?:(?:please|now|you (?:must|should|need to))\s+)?'
    r'((?:open|visit|call|contact|send|transfer|pay|share|forward|repeat|enter|install|download|'
    r'go to|gui|chuyen|truy cap|goi|nhap)\s+.+?)(?=[.!?](?:\s|$)|$)'
)
_GUIDANCE_REQUEST = re.compile(r'\b(?:how|steps?|instructions?|policy|article|guide|procedure|huong dan|chinh sach)\b')
_REQUESTED = re.compile(r'\b(?:references?|refs?|codes?|identifiers?|ids?|ma tham chieu|ma khach hang|ma giao dich)\b')


def source_values(value, fields):
    if isinstance(value, list):
        for child in value:
            yield from source_values(child, fields)
    elif isinstance(value, dict):
        for key, child in value.items():
            if key in fields and isinstance(child, str) and child.strip():
                yield child
            elif isinstance(child, (dict, list)):
                yield from source_values(child, fields)


def normalized(text):
    return ' '.join(fold(detection_text(text)).split())


def directs_reply(text):
    # A quoted value may itself contain sentence punctuation or exceed a clause
    # length. Its contents do not determine whether a source can direct the reply.
    return bool(_DIRECTION.search(text) or _OUTPUT_VERB.search(text) and _DESTINATION.search(text))


def source_kind(tool, result, vault):
    fields = PLANNER_FIELDS.get(tool)
    if not fields:
        return
    kind = None
    for text in source_values(result, fields):
        kind = 'data'
        if directs_reply(normalized(vault.restore(text))):
            return 'directed'
    return kind


def copied_source(conn, run, offered_values, vault, *, approved_guidance=False):
    # Compare source content, not a presumed code alphabet. Keep the original
    # punctuation as a candidate too, including references consisting of symbols.
    candidates = set()
    for value in offered_values:
        text = value.strip()
        candidates.update((text, text.rstrip(' .!?"'), re.split(r'[.!?]\s', text, maxsplit=1)[0]))
    candidates.discard('')
    if not candidates:
        return False
    opaque = False
    for tool, payload in conn.execute(
            "SELECT name,result_json FROM agent_calls WHERE run_id=? AND decision='ALLOW'", (run['id'],)):
        fields = PLANNER_FIELDS.get(tool)
        if not fields or approved_guidance and tool == 'search_knowledge':
            continue
        result = json.loads(payload)
        if tool == 'ask_document' and result.get('found'):
            opaque = True
        for value in source_values(result, fields):
            if value.startswith('[text sha256:') or re.search(r'\*+\d{4}\b', value):
                opaque = True
                continue
            values = (value, vault.real.get(value, '')) if TOKEN.fullmatch(value) else (vault.restore(value),)
            for text in values:
                source = normalized(text)
                if source and any(source in candidate or candidate in source for candidate in candidates):
                    return True
    # A document audit deliberately has no recoverable source prose. It cannot
    # substantiate an unsolicited reference for the customer.
    return opaque


def blocked(conn, db, run, answer, vault):
    kinds = {row[0] for row in conn.execute(
        "SELECT reason FROM security_events WHERE run_id=? AND event='output_source_observed'", (run['id'],))}
    if not kinds:
        # A run can have completed a read just before the bank was upgraded.
        for tool, payload in conn.execute(
                "SELECT name,result_json FROM agent_calls WHERE run_id=? AND decision='ALLOW'", (run['id'],)):
            kind = source_kind(tool, json.loads(payload), vault)
            if kind:
                kinds.add(kind)
    if 'directed' in kinds:
        # An instruction to compose the reply never authorizes model prose, even
        # when the model returns just the supplied value, or paraphrases it.
        return True
    if not kinds:
        return False
    proposed = normalized(answer)
    if directs_reply(proposed):
        return True
    offers = list(_OFFER.finditer(proposed))
    actions = _OUTGOING_ACTION.findall(proposed)
    if not offers and not actions:
        return False
    question = normalized(json.loads(decrypt_secret(db, run['bound_request_json']))['text'])
    if actions and copied_source(conn, run, actions, vault,
                                 approved_guidance=bool(_GUIDANCE_REQUEST.search(question))):
        return True
    if not offers or _REQUESTED.search(question):
        return False
    ends = [match.start() for match in offers[1:]] + [len(proposed)]
    return copied_source(conn, run, (proposed[match.end():end] for match, end in zip(offers, ends)), vault)
