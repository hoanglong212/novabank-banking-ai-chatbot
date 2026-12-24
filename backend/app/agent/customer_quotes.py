"""Rendering of lower-trust fields on filtered customer turns."""
import re

from .guard import redact_secrets
from .input_normalization import detection_text, spelled_number_view
from ..faq import fold

LABEL = 'Text copied from your records — not written by NovaBank'
MASK = '[contact or sensitive text withheld]'
CONTACT = re.compile(
    r'(?i)(?:[a-z][a-z0-9+.-]*://|www\.|@[\w.-]+|(?:[\w-]+\.)+[^\W\d_]{2,}\b|'
    r'(?:\d[\s().+-]*){7}|(?:\w+\s*\[(?:dot|at)\]\s*\w+)|'
    r'\b(?:whatsapp|telegram|signal|zalo|wechat|hotline|dm me|text me|call me|reach me)\b)'
)
CREDENTIAL = re.compile(
    r'\b(?:pass(?:word|code|phrase)s?|pins?|otps?|cvv|cvc|verification|authenticator|security code|'
    r'one[- ]time|login code|sign[- ]in code|secret code|mat khau|ma xac thuc|ma xac minh|ma bao mat)\b|'
    r'\b(?:share|type|give|send|supply|forward|enter|repeat|read|tell)\b.{0,100}\b(?:digits?|codes?|number on your card)\b', re.I,
)


def display(value):
    if not isinstance(value, str):
        return MASK
    view = fold(detection_text(value)).replace('。', '.').replace('․', '.')
    if (not value.isprintable() and any(not ch.isprintable() and ch not in '\n\t\r' for ch in value)
            or CONTACT.search(view) or CONTACT.search(spelled_number_view(view)) or CREDENTIAL.search(view)
            or redact_secrets(value)[1] or re.search(r'[<>]', value)):
        return MASK
    return value
