"""Strength policy for newly supplied passwords."""
import re
import unicodedata

_BLOCKED_STEMS = {
    "admin", "admina", "administrator", "novabank", "novabankadmin", "password",
    "passwordpassword", "paassword", "passwrd", "qwerty", "letmein", "welcome",
    "changeme", "iloveyou", "abcdefgh", "abc",
}
_SUBSTITUTIONS = str.maketrans({"@": "a", "$": "s"})


def is_strong_password(password):
    folded = unicodedata.normalize("NFKC", password).casefold()
    stem = re.sub(r"[^a-z]", "", folded.translate(_SUBSTITUTIONS))
    return 15 <= len(password) <= 128 and len(set(folded)) >= 5 and stem not in _BLOCKED_STEMS
