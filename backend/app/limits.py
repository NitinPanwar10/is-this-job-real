"""Rate limiting with token buckets: each visitor has a bucket that refills slowly, and every request takes one token.
The buckets are in the database, so the limit holds even with several copies of the server."""
import time

from fastapi import HTTPException, Request
from sqlalchemy import insert, select, update

from . import db
from .linking import _key


def take(name: str, size: int, per_seconds: float) -> bool:
    now = time.time()
    b = db.buckets.c
    with db.transaction(f"bucket:{name}") as c:
        row = c.execute(select(b.tokens, b.at).where(b.key == name)).first()
        if not row:
            c.execute(insert(db.buckets).values(key=name, tokens=size - 1, at=now))
            return True
        tokens = min(size, row.tokens + max(0, now - row.at) * size / per_seconds)
        if tokens < 1:
            return False
        c.execute(update(db.buckets).where(b.key == name).values(tokens=tokens - 1, at=now))
        return True


def visitor(request: Request) -> str:
    """A hash, so addresses aren't stored. The header can be faked by someone calling the API directly, so totals are limited too."""
    address = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    return _key("visitor", address)[:32]


def limit(name: str, size: int, per_seconds: float, message: str = "That's a lot at once. Please wait a minute and try again.") -> None:
    if not take(name, size, per_seconds):
        raise HTTPException(429, message)
