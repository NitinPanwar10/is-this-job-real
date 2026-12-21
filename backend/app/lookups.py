"""Facts from outside the message. We ask public registries about a website, and never open the website itself."""
import asyncio
import json
import time
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, insert, select

from . import db
from .settings import LOOKUPS

DAY = 86400
client = httpx.AsyncClient(timeout=4, follow_redirects=True, headers={"User-Agent": "IsThisJobReal/1.0 (student project; https://github.com/NitinPanwar10)"})


def _remembered(key: str):
    with db.transaction() as c:
        row = c.execute(select(db.lookups).where(db.lookups.c.key == key)).first()
    return json.loads(row.value) if row and time.time() - row.at < DAY else None


def _remember(key: str, value):
    with db.transaction() as c:
        c.execute(delete(db.lookups).where(db.lookups.c.key == key))
        c.execute(insert(db.lookups).values(key=key, value=json.dumps(value), at=time.time()))


async def _cached(key: str, ask):
    """The answer in a list, or None if nobody could tell us."""
    if not LOOKUPS:
        return None
    known = await asyncio.to_thread(_remembered, key)
    if known is not None:
        return known
    try:
        value = [await ask()]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return None
    try:
        await asyncio.to_thread(_remember, key, value)
    except Exception:
        pass  # two people asked at once; the other one saved it
    return value


async def age_in_days(site: str) -> int | None:
    """How long ago a website's name was registered, from the official registry (RDAP)."""
    async def ask():
        reply = await client.get(f"https://rdap.org/domain/{site}")
        reply.raise_for_status()
        dates = [e["eventDate"] for e in reply.json().get("events", []) if e.get("eventAction") == "registration"]
        born = datetime.fromisoformat(dates[0].replace("Z", "+00:00")) if dates else None
        return born and (born if born.tzinfo else born.replace(tzinfo=UTC)).timestamp()

    known = await _cached(f"age:{site}", ask)
    return int((time.time() - known[0]) / DAY) if known and known[0] else None


async def official_sites(company: str) -> list[str]:
    """Where Wikidata says a company's website is. Empty when it doesn't know, or when several things share the name."""
    from .extract import site_of

    async def ask():
        api = "https://www.wikidata.org/w/api.php"
        reply = await client.get(api, params={"action": "wbsearchentities", "search": company, "language": "en", "format": "json", "limit": 5})
        same = [r["id"] for r in reply.raise_for_status().json()["search"] if r.get("label", "").lower() == company.lower()]
        if not same:
            return []
        reply = await client.get(api, params={"action": "wbgetentities", "ids": "|".join(same), "props": "claims", "format": "json"})
        found = []
        for item in reply.raise_for_status().json()["entities"].values():
            links = [c["mainsnak"]["datavalue"]["value"] for c in item.get("claims", {}).get("P856", []) if "datavalue" in c["mainsnak"]]
            if links:
                found.append(sorted({site_of(httpx.URL(link).host) for link in links}))
        return found[0] if len(found) == 1 else []

    known = await _cached(f"site:{company.lower()[:80]}", ask)
    return known[0] if known else []
