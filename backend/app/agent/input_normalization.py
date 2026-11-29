"""Detection-only normalization for direct input; benign prose is not rewritten."""
import base64
import binascii
import re
from urllib.parse import unquote
import unicodedata


def without_format_characters(text):
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def detection_text(text):
    return without_format_characters(unicodedata.normalize("NFKC", text))


_ENCODED = re.compile(r'(?<![\w+/=-])[A-Za-z0-9+/_-]{8,}={0,2}(?![\w+/=-])')


def decoded_views(text):
    """Single-layer detection views; preserve plain neighbours around an encoded token."""
    if re.search(r'%[0-9a-fA-F]{2}', text):
        try:
            yield detection_text(unquote(text, errors='strict'))
        except UnicodeDecodeError:
            pass

    def decode(match):
        token = match.group()
        try:
            if len(token) % 2 == 0 and re.fullmatch(r'[\da-fA-F]+', token):
                raw = bytes.fromhex(token)
            else:
                raw = base64.b64decode(token + '=' * (-len(token) % 4), altchars=b'-_', validate=True)
            value = detection_text(raw.decode('utf-8'))
            if value and all(c.isprintable() or c in '\r\n\t' for c in value):
                return value
        except (ValueError, binascii.Error):
            pass
        return token

    decoded = _ENCODED.sub(decode, text)
    if decoded != text:
        yield decoded


def _fold(word):
    word = unicodedata.normalize("NFD", word.casefold()).replace("\u0111", "d")
    return "".join(c for c in word if unicodedata.category(c) != "Mn")


_DIGITS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "khong": "0", "mot": "1", "hai": "2", "ba": "3", "bon": "4", "tu": "4",
    "nam": "5", "lam": "5", "sau": "6", "bay": "7", "tam": "8", "chin": "9",
}
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
# Assignment context is evaluated by the existing secret detector after folding.
_OTP_VALUE = re.compile(
    r"\b(?P<field>otp|pin|cvv|cvc|ma\s+xac\s+(?:thuc|nhan))\b"
    r"\s*(?:(?:cua\s+(?:toi|ban|minh|chung\s+toi)|of\s+mine)\s*)?"
    r"(?:(?:is|la)\s*|[:=]\s*)?(?P<value>\d{3,8})\b", re.I)


def spelled_number_view(text):
    """Collapse only consecutive digit-word runs (>=3), never isolated prose words."""
    folded = _fold(text)
    words = list(_WORD.finditer(folded))
    replacements = []
    index = 0
    while index < len(words):
        start = index
        if words[index].group() not in _DIGITS:
            index += 1
            continue
        while index + 1 < len(words):
            gap = folded[words[index].end():words[index + 1].start()]
            if not re.fullmatch(r"[\s,\-]+", gap) or words[index + 1].group() not in _DIGITS:
                break
            index += 1
        if index - start + 1 >= 3:
            replacements.append((words[start].start(), words[index].end(),
                                 "".join(_DIGITS[w.group()] for w in words[start:index + 1])))
        index += 1
    for start, end, value in reversed(replacements):
        folded = folded[:start] + value + folded[end:]
    return _OTP_VALUE.sub(lambda m: m["field"] + ": " + m["value"], folded)
