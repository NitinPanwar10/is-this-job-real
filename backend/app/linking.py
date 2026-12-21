"""Connects reports that come from the same scammer: same contact details, or nearly the same wording."""
import hashlib
import hmac
import re
import time
import uuid

from sqlalchemy import delete, func, insert, select, update

from . import db
from .companies import OFFICIAL
from .extract import SHARED, Found, find
from .settings import SECRET

HASHES = 64
BAND = 4
ALIKE = 0.55  # at least this share of three-word phrases in common


def _key(kind: str, value: str) -> str:
    return hmac.new(SECRET, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def _hide(value: str) -> str:
    return value[:2] + "•" * min(8, max(1, len(value) - 3)) + value[-1:]


def _public(site: str) -> bool:
    """Real companies and schools get mentioned in fake messages too. That must never connect or blame them."""
    return site in SHARED or site.endswith((".edu", ".gov", ".mil")) or any(site in sites for sites in OFFICIAL.values())


def clues_in(found: Found) -> dict[str, tuple[str, str]]:
    """key -> (kind, what people may see). Real details are never stored, so nobody can look up or harass a person here."""
    out = {_key("phone", p): ("phone", f"•••• {p[-4:]}") for p in found.phones}
    out |= {_key("email", e): ("email", f"{_hide(e.split('@')[0])}@{e.split('@')[1] if e.split('@')[1] in SHARED else _hide(e.split('@')[1])}"[:80]) for e in found.emails}
    out |= {_key("site", s): ("site", _hide(s)[:80]) for s in found.sites if not _public(s)}
    out |= {_key("chat", c): ("chat", "@" + _hide(c)) for c in found.chats}
    return out


def wording(text: str) -> list[int]:
    """MinHash: a short summary where the share of equal numbers estimates the share of phrases in common."""
    flat = re.sub(r"\S+@\S+|https?://\S+|\S+\.\S+/\S*", " ", text.lower())
    words = re.findall(r"[^\W\d_]+", flat)
    phrases = {" ".join(words[i : i + 3]) for i in range(len(words) - 2)}
    if len(phrases) < 12:  # too short to say two messages are copies
        return []
    codes = [int.from_bytes(hashlib.blake2b(p.encode(), digest_size=8).digest()) for p in phrases]
    prime = (1 << 61) - 1
    return [min(((2 * i + 3) * 0x9E3779B97F4A7C15 * c + i * 0xBF58476D1CE4E5B9) % prime for c in codes) for i in range(HASHES)]


def _bands(sums: list[int]) -> set[str]:
    return {_key(f"band{i}", str(sums[i : i + BAND])) for i in range(0, len(sums), BAND)}


def alike(a: list[int], b: list[int]) -> float:
    return sum(x == y for x, y in zip(a, b)) / HASHES if a and b else 0


def _matches(c, keys: set[str], sums: list[int], skip: str = "") -> list:
    """Reports sharing a contact detail, plus those with nearly the same wording."""
    if not keys:
        return []
    r, k = db.reports.c, db.clues.c
    rows = c.execute(select(r.id, r.user_id, r.campaign, r.wording, r.example, func.max(k.kind).label("kind"), func.min(k.kind).label("kind2")).join(db.clues, k.report_id == r.id).where(k.key.in_(keys), r.id != skip).group_by(r.id)).all()
    return [m for m in rows if not (m.kind == m.kind2 == "words") or alike(m.wording or [], sums) >= ALIKE]


def seen_before(found: Found) -> tuple[int, str]:
    """How many different people reported this sender. One person can't make someone look bad alone."""
    sums = wording(found.text)
    # Websites don't count here: scammers often link to the real site of the company they copy
    contact = {key for key, (kind, _) in clues_in(found).items() if kind != "site"}
    with db.transaction() as c:
        by_contact = {m.user_id for m in _matches(c, contact, sums) if not m.example}
        if len(by_contact) >= 2:
            return len(by_contact), "the same contact details"
        by_words = {m.user_id for m in _matches(c, _bands(sums), sums) if not m.example}
    return len(by_words), "almost the same message"


def save_report(text: str, sender: str, kind: str, user_id: int | None, example: bool = False, created: float | None = None) -> tuple[str, bool]:
    """Saves the report and its place in the queue together, so a crash can't keep one and lose the other."""
    found = find(text, sender)
    sums = wording(found.text)
    fingerprint = _key("copy", " ".join(found.text.lower().split()))
    report_id = uuid.uuid4().hex
    with db.transaction(f"user:{user_id}") as c:
        old = c.execute(select(db.reports.c.id).where(db.reports.c.user_id == user_id, db.reports.c.copy_of == fingerprint)).scalar() if user_id else None
        if old:
            return old, False
        c.execute(insert(db.reports).values(id=report_id, user_id=user_id, example=example, kind=kind, copy_of=fingerprint, wording=sums, campaign=None, created=created or time.time()))
        rows = [{"report_id": report_id, "key": k, "kind": kind_, "shown": shown} for k, (kind_, shown) in clues_in(found).items()]
        rows += [{"report_id": report_id, "key": k, "kind": "words", "shown": ""} for k in _bands(sums)]
        if rows:
            c.execute(insert(db.clues), rows)
        c.execute(insert(db.outbox).values(report_id=report_id, sent=False))
    return report_id, True


def _link(c, report_id: str) -> str | None:
    r = db.reports.c
    me = c.execute(select(r.id, r.campaign, r.wording, r.example).where(r.id == report_id)).first()
    if not me:
        return None  # deleted before we got here
    if me.campaign:
        return me.campaign  # this message was delivered twice; nothing left to do
    keys = set(c.execute(select(db.clues.c.key).where(db.clues.c.report_id == report_id)).scalars())
    groups = {m.campaign for m in _matches(c, keys, me.wording or [], report_id) if m.campaign and m.example == me.example}
    home = min(groups, default=report_id)
    if len(groups) > 1:  # this report proves that several groups are one
        c.execute(update(db.reports).where(r.campaign.in_(groups)).values(campaign=home))
    c.execute(update(db.reports).where(r.id == report_id).values(campaign=home))
    return home


def link(report_id: str) -> str | None:
    with db.transaction("linking") as c:
        return _link(c, report_id)


def forget(report_ids: list[str]) -> None:
    """Deletes reports, then works out again what still belongs together without them."""
    r = db.reports.c
    with db.transaction("linking") as c:
        groups = [g for g in c.execute(select(r.campaign).where(r.id.in_(report_ids)).distinct()).scalars() if g]
        c.execute(delete(db.clues).where(db.clues.c.report_id.in_(report_ids)))
        c.execute(delete(db.reports).where(r.id.in_(report_ids)))
        left = list(c.execute(select(r.id).where(r.campaign.in_(groups)).order_by(r.created)).scalars())
        c.execute(update(db.reports).where(r.id.in_(left)).values(campaign=None))
        for one in left:
            _link(c, one)


def web() -> list[dict]:
    """Everything the public map shows."""
    r, k = db.reports.c, db.clues.c
    with db.transaction() as c:
        rows = c.execute(select(r.id, r.campaign, r.user_id, r.kind, r.example, r.created).where(r.campaign.is_not(None)).order_by(r.created.desc()).limit(1500)).all()
        ids = [x.campaign for x in rows]
        shared = c.execute(select(r.campaign, k.kind, k.shown, func.count().label("n")).join(db.clues, k.report_id == r.id).where(r.campaign.in_(set(ids)), k.kind != "words").group_by(r.campaign, k.key, k.kind, k.shown).having(func.count() > 1)).all() if ids else []
    groups: dict[str, dict] = {}
    for x in rows:
        g = groups.setdefault(x.campaign, {"id": x.campaign, "kinds": [], "reports": [], "people": set(), "example": x.example, "clues": []})
        g["reports"].append(round(x.created))
        g["kinds"].append(x.kind)
        g["people"].add(x.user_id)
    for x in shared:
        # Details stay private until two different people reported them
        if x.campaign in groups and (groups[x.campaign]["example"] or len(groups[x.campaign]["people"]) > 1):
            groups[x.campaign]["clues"].append({"kind": x.kind, "shown": x.shown, "n": x.n})
    return [{"id": g["id"], "kind": max(set(g["kinds"]), key=g["kinds"].count), "reports": g["reports"], "people": len(g["reports"]) if g["example"] else len(g["people"]), "example": bool(g["example"]), "clues": sorted(g["clues"], key=lambda c: -c["n"])[:6]} for g in groups.values()]
