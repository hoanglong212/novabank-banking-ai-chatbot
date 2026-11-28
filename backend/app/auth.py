"""Password login issuing short-lived HS256 JWTs for the fictional demo customers.

Local demo identity: MFA, persisted sessions and credential-version checks.
"""
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
import jwt
from fastapi import HTTPException, status
from .config import setting

ISSUER = 'novabank-demo'


def _key(name):
    # One key per purpose, each from its own env var, so a leak of one cannot forge the others (R8).
    # Unset means a random per-process key: restart invalidates what it signed (access JWTs, pending codes, QR).
    return setting(name) or secrets.token_urlsafe(48)


SECRET = _key('JWT_SECRET')                    # sign-in and delegated agent JWTs
QR_KEY = _key('QR_SIGNING_KEY')                # NBQR1 payload signatures
OTP_KEY = _key('OTP_HASH_KEY')                 # sign-in, action and transfer OTP digests
TRANSFER_TOKEN_KEY = _key('TRANSFER_TOKEN_KEY')  # per-transfer confirmation tokens (aud=transfer-confirm)
SECRET_ENV = ('JWT_SECRET', 'QR_SIGNING_KEY', 'OTP_HASH_KEY', 'TRANSFER_TOKEN_KEY', 'MFA_ENCRYPTION_KEY')
TTL_SECONDS = 300


@dataclass(frozen=True)
class DemoPrincipal:
    id: str
    name: str
    password_hash: str
    accounts: tuple[str, ...]
    role: str = 'customer'
    auth_version: int = 0
    session_id: str | None = None
    must_change_password: bool = False

    @property
    def permissions(self) -> frozenset[str]:
        return ROLE_PERMISSIONS.get(self.role, frozenset())


ROLE_PERMISSIONS = {
    'customer': frozenset({'banking:own', 'notifications:own'}),
    'support': frozenset({'support:read', 'support:write', 'notifications:own'}),
    'operations': frozenset({'admin:transactions:read', 'admin:audit:read', 'notifications:own'}),
    'auditor': frozenset({'admin:transactions:read', 'admin:audit:read', 'notifications:own'}),
    'admin': frozenset({'admin:transactions:read', 'admin:audit:read', 'notifications:own', 'settings:write', 'support:read', 'support:write'}),
}


# Identity metadata is public; no usable seeded password or verifier is shipped.
# The identity migration hashes configured/generated credentials per database.
_dummy_salt = secrets.token_hex(16)
DUMMY_HASH = "pbkdf2_sha256$310000$" + _dummy_salt + "$" + hashlib.pbkdf2_hmac(
    "sha256", secrets.token_bytes(32), bytes.fromhex(_dummy_salt), 310000).hex()
DEMO_USERS = tuple(
    DemoPrincipal(name, name.title(), DUMMY_HASH, accounts, role)
    for name, accounts, role in (
        ("alice", ("ACC-ALICE-001",), "customer"),
        ("bob", ("ACC-BOB-001",), "customer"),
        ("charlie", ("ACC-CHARLIE-001",), "customer"),
        ("support", (), "support"), ("operations", (), "operations"),
        ("auditor", (), "auditor"), ("admin", (), "admin"),
    )
)
USERS = {u.id: u for u in DEMO_USERS}


def verify_password(password: str, stored: str) -> bool:
    _, iterations, salt, expected = stored.split('$')
    actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(iterations)).hex()
    return hmac.compare_digest(actual, expected)


def issue_token(user: DemoPrincipal) -> str:
    now = int(time.time())
    claims = {'sub': user.id, 'name': user.name, 'iss': ISSUER, 'iat': now, 'exp': now + TTL_SECONDS,
              'ver': user.auth_version, 'sid': user.session_id}
    if user.must_change_password:
        claims['must_change_password'] = True
    return jwt.encode(claims, SECRET, algorithm='HS256')


def session_claims(token):
    return jwt.decode(token, SECRET, algorithms=['HS256'], issuer=ISSUER,
                      options={'require': ['sub', 'exp', 'iat', 'iss', 'sid', 'ver']})


class PasswordChangeRequired(Exception):
    pass


def restricted_bearer(value):
    if not value.startswith(b'Bearer '):
        return False
    try:
        return session_claims(value[7:]).get('must_change_password') is True
    except jwt.InvalidTokenError:
        return False


def authenticate(authorization: str | None) -> DemoPrincipal:
    from .dependencies import get_db
    from .identity import lookup_principal
    from . import session_security as security
    from dataclasses import replace
    from contextlib import closing
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Please sign in')
    try:
        claims = session_claims(authorization[7:])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Session expired. Please sign in again.')
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Invalid session. Please sign in again.')
    user = lookup_principal(get_db(), claims['sub'])
    if user is None or type(claims['ver']) is not int or claims['ver'] != user.auth_version or not isinstance(claims['sid'], str):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Invalid session. Please sign in again.')
    with closing(get_db().connect()) as conn:
        security.active_session(conn, claims['sid'], user.id, user.auth_version, security.timestamp())
    return replace(user, session_id=claims['sid'], must_change_password=claims.get('must_change_password') is True)
