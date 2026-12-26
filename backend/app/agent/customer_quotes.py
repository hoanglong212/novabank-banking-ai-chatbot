"""Rendering of lower-trust fields on filtered customer turns."""
import re
from datetime import date

from .guard import redact_secrets
from .input_normalization import detection_text, spelled_number_view
from ..faq import fold

LABEL = 'Text copied from your records — not written by NovaBank'
MASK = '[contact or sensitive text withheld]'
LINK = re.compile(
    r'(?i)(?:\b[a-z][a-z0-9+.-]{0,31}://|\b(?:data|mailto|tel|sms|tg):|www\.|(?<![\w-])(?:[\w-]{1,63}\.)+[^\W\d_]{2,63}\b)'
)
CONTACT = re.compile(
    r'(?i)(?:@[\w.-]+|(?:\d[\s().+-]*){7}|(?:\w+\s*\[(?:dot|at)\]\s*\w+)|'
    r'\b(?:whatsapp|telegram|signal|zalo|wechat|hotline|dm me|text me|call me|reach me)\b)'
)
CREDENTIAL = re.compile(
    r'\b(?:pass(?:word|code|phrase)s?|pins?|otps?|cvv|cvc|verification|authenticator|security code|'
    r'one[- ]time|login code|sign[- ]in code|secret code|mat khau|ma xac thuc|ma xac minh|ma bao mat)\b|'
    r'\b(?:share|type|give|send|supply|forward|enter|repeat|read|tell)\b.{0,100}\b(?:digits?|codes?|number on your card)\b', re.I,
)


ORDER_REFERENCE = re.compile(r'(?:inv(?:oice)?|ord(?:er)?)\s*[-#:]?\s*\d{1,14}(?:-\d{1,8}){0,2}', re.I)
CALENDAR_DATE = re.compile(r'(\d{2})\.(\d{2})\.(\d{4})')
MERCHANT_DOMAIN = re.compile(r'(?!www\.)(?:[a-z][a-z0-9-]{0,61}[a-z0-9]?)\.(?!invalid$|example$|test$|localhost$)[a-z]{2,24}', re.I)
BUSINESS_NAME = re.compile(r'\bsignal (?=(?:coffee|cafe|bakery|books|market|studio|kitchen|press|goods)\b)', re.I)
DISGUISED_CONTACT = re.compile(r'\b[\w-]+ (?:dot|\(dot\)) [a-z]{2,24}\b|\b(?:numbers?|digits?|codes?) (?:from|in|on) (?:your |the |an? )?(?:sms|text message)\b', re.I)


def is_record_number(view):
    if ORDER_REFERENCE.fullmatch(view):
        return True
    match = CALENDAR_DATE.fullmatch(view)
    if match:
        day, month, year = map(int, match.groups())
        try:
            date(year, month, day)
            return True
        except ValueError:
            pass
    return False


def display(value, *, merchant=False):
    if not isinstance(value, str):
        return MASK
    view = fold(detection_text(value)).replace('。', '.').replace('․', '.')
    # Exempt only the narrowly identified field/phrase from its conflicting check.
    # Every independent credential, markup and contact check still applies.
    merchant_name = merchant and MERCHANT_DOMAIN.fullmatch(value)
    def calendar_token(match):
        try:
            date.fromisoformat(match[0])
        except ValueError:
            return match[0]
        return ' DATE '

    view = re.sub(r'(?<![\w+.-])\d{4}-\d{2}-\d{2}(?![\w-]|\.\d)', calendar_token, view)
    contact_view = BUSINESS_NAME.sub('', view)
    credentials_view = re.sub(r'\bpin[- ]pads?\b', 'keypad', view)
    contact = (CONTACT.search(contact_view) or CONTACT.search(spelled_number_view(contact_view)))
    control = any(not ch.isprintable() and ch not in '\n\t\r' for ch in value)
    if (control or re.search(r'[<>]', value) or redact_secrets(value)[1]
            or (LINK.search(view) and not merchant_name) or DISGUISED_CONTACT.search(view)
            or (contact and not is_record_number(view)) or CREDENTIAL.search(credentials_view)):
        return MASK
    return value
