"""One check, from pasted text to answer."""
import asyncio
import re
from dataclasses import dataclass

from . import ai, linking, lookups
from .companies import OFFICIAL, imitates, mentioned
from .extract import FREE_MAIL, SHARED, SHORT_LINKS, Found, find
from .signs import NEXT, Sign, answer, as_json, make, read

SCHOOL = re.compile(r"\b(?:professor|prof\.|dr\.|university|college|department of|faculty|research assistant)\b", re.I)
JOB = re.compile(r"\b(?:jobs?|work\w*|hir(?:e|ing|ed)|position|role|recruit\w*|interview\w*|salary|intern\w*|careers?|employ\w*|candidate|opportunit\w+|applicant|application|resume|cv|paid|pay|earn|shift|assistant|team|lab|shift)\b", re.I)


def best(company: str, sites: set[str]) -> str:
    """The two main addresses, for showing to people."""
    return " or ".join(sorted(sites, key=lambda s: (company.lower().split()[0] not in s, not s.endswith(".com"), len(s)))[:2])


@dataclass
class Result:
    found: Found
    signs: list[Sign]
    facts: list[str]
    missing: list[str]
    verdict: str
    kind: str
    ai: bool  # did the AI read it?


async def check(message: str, sender: str = "", use_ai: bool = True, look: bool = True) -> Result:
    found = find(message, sender)
    signs = {s.kind: s for s in read(found.text)}
    facts, missing = [], []

    own = [s for s in found.sites if s not in SHARED]
    ages, from_ai, matches = await asyncio.gather(
        asyncio.gather(*(lookups.age_in_days(s) for s in own[:4])) if look else asyncio.sleep(0, []),
        ai.read(found.text) if use_ai else asyncio.sleep(0, None),
        asyncio.to_thread(linking.seen_before, found) if look else asyncio.sleep(0, (0, "")),
    )
    company = mentioned(found.text)
    if from_ai:
        company = company or from_ai[0]
        for s in from_ai[1]:
            signs.setdefault(s.kind, s)
    elif use_ai:
        missing.append("The AI reader wasn't available, so only the fixed rules read the wording.")

    # Is the sender who they say they are?
    official = OFFICIAL.get(company) or (set(await lookups.official_sites(company)) if company and look else set())
    senders = {e.split("@")[1]: e for e in found.emails}
    for site in own:
        if brand := imitates(site):
            signs["look_alike"] = make("look_alike", f"{site} isn't one of {brand}'s websites ({best(brand, OFFICIAL[brand])})", "lookup")
    for host, address in senders.items():
        site = find(address).sites[0] if find(address).sites else host
        if site in FREE_MAIL and (company or SCHOOL.search(found.text)):
            signs["private_mail"] = make("private_mail", f"{address}, for a message about {company or 'a university job'}", "lookup")
        elif site in official:
            facts.append(f"{site} is {company}'s own website. Sender addresses can be faked, so still confirm on that site.")
        elif official and site not in SHARED and "look_alike" not in signs:
            signs["wrong_site"] = make("wrong_site", f"{site}, but {company} uses {best(company, official)}", "lookup")
    if any(h in SHORT_LINKS for h in found.sites):
        signs["hidden_link"] = make("hidden_link", next(h for h in found.hosts if h in SHORT_LINKS), "lookup")

    for site, days in zip(own, ages):
        if days is None:
            missing.append(f"We couldn't find out how old {site} is.")
        elif days < 180:
            kind = "brand_new_site" if days < 30 else "new_site"
            signs[kind] = make(kind, f"{site} was registered {days} day{'s' * (days != 1)} ago" if days < 60 else f"{site} was registered {days // 30} months ago", "lookup")
        else:
            years = days // 365
            facts.append(f"{site} has existed for {years} year{'s' * (years != 1)}." if years else f"{site} is {days // 30} months old.")

    people, how = matches
    if people >= 2:
        signs["reported"] = make("reported", f"{people} people reported {how}", "reports")

    ordered = sorted(signs.values(), key=lambda s: -s.points)
    verdict = answer(ordered, len(found.text.split()), from_ai is not None)
    if verdict == "clear" and not JOB.search(found.text):
        verdict = "unsure"
    return Result(found, ordered, facts, missing if look else [], verdict, ordered[0].kind if ordered else "other", from_ai is not None)


def show(r: Result) -> dict:
    return {"verdict": r.verdict, "signs": [as_json(s) for s in r.signs], "facts": r.facts, "missing": r.missing, "next": NEXT[r.verdict]}
