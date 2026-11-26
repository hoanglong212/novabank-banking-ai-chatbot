"""Detection-only normalization for direct input; benign prose is not rewritten."""
import re
import unicodedata


def without_format_characters(text):
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def detection_text(text):
    return without_format_characters(unicodedata.normalize("NFKC", text))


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
