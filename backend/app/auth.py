"""Accounts. Passwords are stored as scrypt hashes, and a sign-in is a random token in a cookie that page scripts can't read."""
import hashlib
import hmac
import re
import secrets
import time

from fastapi import Cookie, HTTPException, Response
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError

from . import db
from .settings import ONLINE

COOKIE = "session"
STAY = 30 * 86400
_hash = lambda password, salt: hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()
_token = lambda raw: hashlib.sha256(raw.encode()).hexdigest()
_NOBODY = f"{'00' * 16}${_hash(secrets.token_hex(8), bytes(16))}"


def join(name: str, password: str) -> int:
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", name):
        raise HTTPException(422, "Names are 3 to 30 letters, numbers, dots or dashes.")
    if len(password) < 10:
        raise HTTPException(422, "Use at least 10 characters for the password.")
    salt = secrets.token_bytes(16)
    try:
        with db.transaction() as c:
            return c.execute(insert(db.users).values(name=name.lower(), password=f"{salt.hex()}${_hash(password, salt)}")).inserted_primary_key[0]
    except IntegrityError:
        raise HTTPException(409, "That name is taken.") from None


def check_password(name: str, password: str) -> int:
    with db.transaction() as c:
        row = c.execute(select(db.users).where(db.users.c.name == name.lower())).first()
    salt, good = (row.password if row else _NOBODY).split("$")  # same work for unknown names, so timing gives nothing away
    if not hmac.compare_digest(_hash(password, bytes.fromhex(salt)), good) or not row:
        raise HTTPException(401, "That name and password don't match.")
    return row.id


def sign_in(user_id: int, response: Response) -> None:
    raw = secrets.token_urlsafe(32)
    with db.transaction() as c:
        c.execute(delete(db.sessions).where(db.sessions.c.expires < time.time()))
        c.execute(insert(db.sessions).values(token=_token(raw), user_id=user_id, expires=time.time() + STAY))
    response.set_cookie(COOKIE, raw, max_age=STAY, httponly=True, secure=ONLINE, samesite="lax", path="/api")


def sign_out(raw: str | None, response: Response) -> None:
    if raw:
        with db.transaction() as c:
            c.execute(delete(db.sessions).where(db.sessions.c.token == _token(raw)))
    response.delete_cookie(COOKIE, path="/api")


def maybe_user(session: str | None = Cookie(None)):
    if not session:
        return None
    with db.transaction() as c:
        return c.execute(select(db.users.c.id, db.users.c.name).join(db.sessions).where(db.sessions.c.token == _token(session), db.sessions.c.expires > time.time())).first()


def user(session: str | None = Cookie(None)):
    found = maybe_user(session)
    if not found:
        raise HTTPException(401, "Please sign in first.")
    return found
