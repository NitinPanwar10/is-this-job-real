"""Finds the facts in a message that can be checked: addresses, websites, phone numbers and chat names."""
import re
import unicodedata
from dataclasses import dataclass, field

import phonenumbers
import tldextract

_split = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)  # uses the list that comes with the package

FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "live.com", "aol.com", "icloud.com", "me.com", "proton.me", "protonmail.com", "mail.com", "gmx.com", "zoho.com", "yandex.com", "ymail.com", "msn.com", "zohomail.com", "tutanota.com", "rediffmail.com"}
SHORT_LINKS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "rb.gy", "ow.ly", "shorturl.at", "t.ly", "rebrand.ly", "s.id", "tiny.cc", "buff.ly"}
# Sites that thousands of honest companies share. They never count as a clue about one sender.
SHARED = FREE_MAIL | SHORT_LINKS | {
    "google.com", "forms.gle", "zoom.us", "microsoft.com", "linkedin.com", "indeed.com", "joinhandshake.com", "glassdoor.com", "ziprecruiter.com", "monster.com", "dice.com", "calendly.com", "docusign.com", "docusign.net", "dropbox.com",
    "greenhouse.io", "lever.co", "myworkdayjobs.com", "workday.com", "myworkday.com", "ashbyhq.com", "icims.com", "smartrecruiters.com", "workable.com", "bamboohr.com", "jobvite.com", "taleo.net", "successfactors.com", "oraclecloud.com", "breezy.hr", "recruitee.com", "teamtailor.com", "rippling.com", "paylocity.com", "ultipro.com", "adp.com", "hackerrank.com", "codesignal.com", "hirevue.com", "eightfold.ai", "brassring.com", "avature.net", "phenompeople.com",
    "whatsapp.com", "wa.me", "t.me", "telegram.org", "telegram.me", "signal.org", "facebook.com", "instagram.com", "youtube.com", "x.com", "twitter.com", "github.com", "apple.com", "wordpress.com", "wixsite.com", "squarespace.com",
}

NOT_SITES = {"asp.net", "node.js", "vue.js", "next.js", "socket.io"}

EMAIL = re.compile(r"(?<![/\w.+-])[\w.+-]{1,64}@(?:[a-z0-9-]{1,63}\.)+[a-z]{2,24}", re.I)
LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+|(?<![\w@.-])(?:[a-z0-9-]{1,63}\.)+(?-i:[a-z]{2,24})(?:/[^\s<>\"')\]]*)?(?![\w@])", re.I)
CHAT = re.compile(r"(?:t(?:elegram)?\.me/|telegram[^\w@]{0,12}(?:(?:id|handle|username|at|is|on|me)\W{1,3}){0,2}@|signal[^\w@]{0,12}@)([a-z][\w]{3,31})", re.I)


@dataclass
class Found:
    text: str
    emails: list[str] = field(default_factory=list)
    sites: list[str] = field(default_factory=list)  # registered names only: jobs.example.com is example.com
    hosts: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    chats: list[str] = field(default_factory=list)


def clean(text: str) -> str:
    """Undo tricks that hide words from a checker, like invisible letters or look-alike ones."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch) not in ("Cf", "Cc"))
    text = text.translate(str.maketrans("’‘“”–—", "''\"\"--"))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def site_of(host: str) -> str:
    parts = _split(host.lower().strip("."))
    return f"{parts.domain}.{parts.suffix}" if parts.domain and parts.suffix else ""


def find(message: str, sender: str = "") -> Found:
    body = clean(message)
    out = Found(body)
    everything = f"{clean(sender)}\n{body}"
    unique = lambda items: list(dict.fromkeys(i for i in items if i))
    out.emails = unique(m.group().lower().strip(".") for m in EMAIL.finditer(everything))
    without = EMAIL.sub(" ", everything)
    links = [re.sub(r"^https?://", "", m.group(), flags=re.I) for m in LINK.finditer(without)]
    # "user@bank.com" inside a link hides the real host, which comes after the @
    out.hosts = unique(re.split(r"[/?#:]", link)[0].split("@")[-1].lower().removeprefix("www.").strip(".") for link in links)
    out.hosts = [h for h in out.hosts if site_of(h) and h not in NOT_SITES]
    out.sites = unique([site_of(e.split("@")[1]) for e in out.emails] + [site_of(h) for h in out.hosts])
    numbers = [m.number for m in phonenumbers.PhoneNumberMatcher(LINK.sub(" ", without), "US")]
    numbers += [phonenumbers.parse("+" + n) for n in re.findall(r"(?:wa\.me/|whatsapp\.com/send\?phone=)\+?(\d{8,15})", everything, re.I)]
    out.phones = unique(phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164) for n in numbers)
    out.chats = unique(m.group(1).lower() for m in CHAT.finditer(everything))
    return out


def hide_contacts(text: str) -> str:
    """The version the AI sees: no phone numbers, and no names in front of the @."""
    text = EMAIL.sub(lambda m: "[address]@" + m.group().split("@")[1], text)
    for match in reversed(list(phonenumbers.PhoneNumberMatcher(text, "US"))):
        text = text[: match.start] + "[phone]" + text[match.end :]
    return text
