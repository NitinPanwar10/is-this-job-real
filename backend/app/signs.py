"""The warning signs, the words that give them away, and how they add up to an answer."""
import re
from dataclasses import asdict, dataclass

FTC = "https://consumer.ftc.gov/articles/job-scams"
FTC_TEXT = "https://consumer.ftc.gov/consumer-alerts/2026/04/job-offer-text-probably-scam"
FTC_TASK = "https://consumer.ftc.gov/consumer-alerts/2025/08/how-spot-avoid-task-scams"
FTC_STUDENT = "https://consumer.ftc.gov/consumer-alerts/2025/05/college-students-avoid-scammers-while-you-job-hunt"


@dataclass
class Sign:
    kind: str
    title: str
    why: str
    points: int  # 4: almost never honest, 2: worrying, 1: worth noticing
    proof: str = ""  # the exact words, or what a lookup found
    source: str = ""
    by: str = "rule"  # "rule", "lookup", "reports" or "ai"


KINDS: dict[str, tuple[int, str, str, str]] = {
    "pay_first": (4, "They want you to pay", "Honest employers never charge you to get a job, train or buy equipment.", FTC),
    "fake_check": (4, "They send a check and want some money back", "The check bounces days later, and you owe the bank all of it.", FTC),
    "task_scam": (4, "Paid to like, rate or click", "These start with small payouts, then ask you to deposit your own money.", FTC_TASK),
    "reshipping": (4, "Receiving and resending packages", "The goods are often bought with stolen cards. It's never a real job.", FTC),
    "money_mule": (4, "Moves other people's money through your bank", "That money is usually stolen, and you can be held responsible.", FTC),
    "look_alike": (4, "The website copies a real company's name", "The name is in the address, but the site isn't theirs.", ""),
    "brand_new_site": (4, "The website is only days old", "Scammers throw sites away and register new ones.", ""),
    "secret_info": (2, "Asks for private details early", "Your Social Security number, bank details or ID aren't needed before a real offer.", FTC),
    "bank_login": (4, "Asks for a bank login or security code", "Payroll never needs your password or codes. They open your account.", FTC),
    "chat_app": (2, "Moves you to a chat app", "Scammers prefer WhatsApp, Telegram and Signal, because accounts there are hard to trace.", FTC_TEXT),
    "no_interview": (2, "Hired without a real interview", "A real employer wants to speak with you before hiring you.", FTC_STUDENT),
    "easy_money": (2, "Big pay for little work", "The FTC calls offers like this almost certainly a scam.", FTC),
    "private_mail": (2, "A free email account, not a company one", "Recruiters at a company write from the company's own address.", ""),
    "wrong_site": (2, "The address isn't the company's", "It could be an outside recruiter. Ask the company on its own website.", ""),
    "new_site": (2, "The website is only months old", "That can be honest for a new company, but not for an established one.", ""),
    "reported": (2, "Other people reported this sender", "Different people sent us messages with the same contact details or wording.", ""),
    "unexpected": (1, "It came out of nowhere", "Be careful with job messages you never applied for.", FTC_TEXT),
    "reply_yes": (1, "Just wants you to reply YES", "Any reply tells them your number works. The FTC warns about this one.", FTC_TEXT),
    "hurry": (1, "It rushes you", "Pressure keeps people from checking.", ""),
    "no_name": (1, "It doesn't use your name", "It may have been sent to thousands of people.", ""),
    "hidden_link": (1, "The link hides where it goes", "Short links are normal on social media, but odd in a job offer.", ""),
}

_MONEY = r"(?:[$£€₹]\s?\d[\d,.]*k?|\d[\d,.]*\s?(?:usd|dollars|inr|rs\.?|rupees|usdt))"
_FEE = r"(?:(?:registration|training|application|processing|onboarding|starter|security|refundable|activation|certification|background check|enrol?lment|joining|equipment|shipping|courier|laptop|visa|insurance)\s+(?:kit\s+|and \w+\s+)?(?:fees?|deposit|payment|charges?|cost))"
_APPS = r"(?:whats\s?app|telegram|signal(?:\s+(?:app|messenger))?|wechat|wire app|zangi)"
RULES: dict[str, list[str]] = {
    "money_mule": [r"\b(?:your|own|personal) bank account\b[^!?]{0,80}\b(?:keep|transfer|send|forward|remit)\b[^.!?\n]{0,60}\b(?:rest|remaining|balance|bitcoin|crypto\w*|partners?|office|funds|money)\b", r"\bkeep\s+(?:an? )?\d+\s?(?:%|percent)\b[^.!?\n]{0,60}\b(?:transfer|send|forward)\b"],
    "pay_first": [
        rf"\b(?:pay|send|transfer|submit|deposit|remit|cover)\b[^.!?\n]{{0,50}}\b{_FEE}",
        rf"\b{_FEE}\b[^.!?\n]{{0,40}}(?:{_MONEY}|\b(?:rs|usd)\b|\b(?:required|is due|must be paid|payable|via|through)\b)",
        rf"{_MONEY}\s+(?:\w+\s+){{0,2}}{_FEE}",
        r"\b(?:buy|purchase|get|pick up)\b[^.!?\n]{0,40}\b(?:gift cards?|steam cards?|itunes cards?|apple cards?|google play cards?)\b",
        r"\b(?:pay|send|deposit)\b[^.!?\n]{0,40}\b(?:bitcoin|btc|usdt|crypto\w*|zelle|cash ?app|venmo|western union|moneygram|upi)\b",
        r"\b(?:you(?:'ll| will)?|please)\s+(?:need to\s+|have to\s+|must\s+)?(?:pay|purchase|buy)\b[^.!?\n]{0,60}\b(?:reimburse\w*|refund\w*)",
    ],
    "fake_check": [
        r"\b(?:deposit|cash|print)\b[^.!?\n]{0,30}\b(?:check|cheque|cashier'?s check)\b[^!?]{0,160}\b(?:send|transfer|buy|purchase|vendor|remaining|balance|forward|equipment|supplies)\b",
        r"\b(?:check|cheque)\b[^.!?\n]{0,30}\b(?:mailed|sent|emailed|delivered)\b[^!?]{0,80}\b(?:deposit|cash) it\b",
        r"\b(?:mail|send|issue|email)\w*\s+(?:you\s+)?(?:a\s+|the\s+)?(?:\w+\s+)?(?:check|cheque)\b[^!?]{0,140}\b(?:equipment|supplies|vendor|deposit|office|laptop|errands?)\b",
    ],
    "task_scam": [
        r"\b(?:leave|write|post|give)\b[^.!?\n]{0,25}\b(?:5|five)[ -]?stars?\b[^!?]{0,120}\b(?:paid|per review|earn|each|get)\b",
        r"\b(?:\d+ )?(?:clicks|likes|tasks|reviews|ratings)\b[^!?]{0,120}\b(?:usdt|commission)\b",
        rf"\b(?:like|rate|rating|liking|review|reviewing|subscribe to|subscribing to|follow|following|boost\w*|optimi[sz](?:e|ing)|click(?:ing)? on)\b[^.!?\n]{{0,30}}\b(?:youtube|videos?|\d* ?apps?|hotels?|merchants?|google maps?|tiktok|instagram|ads|movies|songs)\b[^!?]{{0,130}}(?:\bper (?:like|task|follow|review|click|video|day|set)\b|\beach (?:like|task|follow|review|click|video)\b|\bdaily (?:salary|pay\w*|commission)\b|\bcommissions? of\b|{_MONEY}[^.!?\n]{{0,15}}\b(?:every|per|a) (?:\d+ )?(?:days?|task|set)\b)",
        rf"(?:\b(?:earn|paid|get)\b|{_MONEY})[^!?]{{0,80}}\b(?:for|by|per)\b[^.!?\n]{{0,20}}\b(?:liking|rating|reviewing|subscribing|following|boosting|clicking|every like|each like)\b",
        r"\b(?:complete|finish|submit)\b[^.!?\n]{0,30}\b(?:simple|online|daily|easy|\d+)\s+(?:\w+\s+)?tasks?\b[^!?]{0,100}\b(?:commission|earn|withdraw|recharge|top[- ]up|payout)",
        r"\b(?:recharge|top[- ]up)\b[^.!?\n]{0,40}\b(?:account|wallet|balance)\b",
    ],
    "reshipping": [
        r"\b(?:receive|inspect|accept|collect)\b[^.!?\n]{0,40}\b(?:packages?|parcels?|mail)\b[^!?]{0,90}\b(?:re-?ship\w*|repack\w*|re-?send|new labels?|relabel\w*|prepaid labels?)\b",
        r"\b(?:boxes|packages?|parcels?)\b[^!?]{0,60}\b(?:swap|change|replace|put|stick)\b[^.!?\n]{0,20}\blabels?\b",
        r"\b(?:receive|inspect|accept|collect)\b[^.!?\n]{0,40}\b(?:packages?|parcels?)\b[^.!?\n]{0,30}\b(?:at|from) (?:your )?(?:home|house|address|apartment)\b[^!?]{0,60}\b(?:forward|ship|send|mail)\b",
        r"\b(?:reshipping|parcel forwarding|package handler)\b[^.!?\n]{0,40}\b(?:from|at) home\b",
    ],
    "secret_info": [
        r"\b(?:send|email|provide|reply|share|submit|need|confirm|give|text)\b[^!?\n]{0,60}\byour\b[^!?\n]{0,70}\b(?:social security(?: number)?|ssn|bank (?:account|details|name|information)|account number|routing number|debit card|credit card|passport|aadhaa?r|pan card)\b",
        r"\b(?:photo|picture|copy|front and back|image)s?\s+of\s+your\s+(?:id|driver'?s licen[cs]e|passport|debit card|credit card)\b",
    ],
    "bank_login": [r"\b(?:username|login|password)\b[^.!?\n]{0,40}\b(?:your bank|online banking)\b", r"\b(?:online banking|bank(?:ing)?|id\.me)\s+(?:login|password|username|credentials|log-in)\b", r"\b(?:send|share|give|tell|text|forward)\b[^.!?\n]{0,40}\b(?:verification code|otp|one[- ]time (?:code|password)|security code)\b"],
    "chat_app": [
        rf"\b(?:add|contact|message|text|reach|write|chat|continue|connect|download|install|join|interview\w*|proceed|move|reply|briefing|dm|ping)\b[^.!?\n]{{0,70}}\b{_APPS}\b",
        rf"\b{_APPS}\b[^.!?\n]{{0,30}}(?:\[phone\]|\+?\d[\d\s()-]{{7,}}|@\w{{3,}}|\b(?:number|id|interview|group|only)\b)", r"\b(?:wa\.me|t\.me)/\S+",
    ],
    "no_interview": [
        r"\b(?:no|without(?: an?)?)\s+(?:\w+\s+)?interview\b", r"\b(?:text|chat|email|online messaging)[- ](?:based |only )?interview\b", r"\binterview\b[^.!?\n]{0,40}\b(?:via|over|through|by|on)\s+(?:text|chat|email|messag\w+|telegram|whats\s?app|signal)\b",
        r"\b(?:you(?:'ve| have)? (?:are |been |were )?(?:already )?(?:hired|selected|approved|shortlisted|accepted))\b(?:(?!interview)[^.!?\n]){0,60}\b(?:immediately|start (?:today|tomorrow|now)|for the (?:\w+ )?(?:position|job|role))", r"\bstart (?:immediately|today)\b[^.!?\n]{0,30}\bno experience\b",
    ],
    "easy_money": [
        rf"\b\d+\s*(?:(?:-|to)\s*\d+\s*)?(?:minutes?|mins|hours?|hrs?)\s+(?:a|per|each|every)?\s*day\b[^!?]{{0,60}}{_MONEY}[^.!?\n]{{0,25}}\b(?:daily|a day|per day)\b",
        rf"{_MONEY}\s*(?:[-–to]+\s*{_MONEY}?\s*)?(?:per|a|/|every|each)?\s*(?:day|daily|hour)?[^!?\n]{{0,70}}\b(?:only|just)\s+(?:\w+\s+){{0,2}}(?:\d+|an?|one|two|few)[\s\w-]{{0,12}}\b(?:minutes?|mins?|hours?|hrs?)",
        rf"\b(?:only|just)\s+(?:\w+\s+){{0,2}}\d+[\s\w-]{{0,12}}\b(?:minutes?|mins|hours?|hrs?)\b[^!?]{{0,90}}{_MONEY}", rf"\b(?:earn|make)\b[^.!?\n]{{0,30}}{_MONEY}[^.!?\n]{{0,20}}\b(?:daily|per day|a day|every day|/day)\b", r"\b(?:earn|make) (?:thousands|easy money|unlimited income)\b[^.!?\n]{0,40}\b(?:from home|online|week|month|no experience)\b",
        r"\b(?:no experience|no skills?)\b[^.!?\n]{0,60}" + _MONEY + r"\s*(?:/|per |a )?(?:day|daily|week)",
    ],
    "unexpected": [r"\b(?:we|i)\s+(?:recently\s+)?(?:found|came across|saw|received|noticed|reviewed|got)\b[^.!?\n]{0,25}\b(?:resume|profile|cv|number|contact)\b[^.!?\n]{0,60}\b(?:online|platform|recruit\w+|job (?:site|board)s?|agenc\w+|indeed|ziprecruiter|database)\b", r"\byour (?:resume|profile|background) (?:has been|was|is) (?:recommended|selected|shortlisted|recommend)\b"],
    "reply_yes": [r"\b(?:reply|respond|text|send)\b(?: back)?(?: with)?(?: the word)?\s*[\"']?(?:yes|interested|1|job)\b(?!\s+(?:to )?(?:apply|application))"],
    "hurry": [r"\b(?:limited (?:slots|spots|positions|places)|only \d+ (?:slots|spots|positions|places)|act (?:now|fast)|urgent(?:ly)? (?:hiring|required|needed|response)|within (?:the next )?(?:\d+|one|two) hours?|offer expires (?:today|tonight)|before (?:midnight|it'?s too late)|respond (?:immediately|asap|urgently))\b"],
    "no_name": [r"^\W*(?:dear|hello|hi|greetings|attention)\W+(?:dear\s+)?(?:applicants?|candidates?|sir(?:\s*/\s*| or )?(?:madam|ma'?am)?|job ?seekers?|students?|friend|user|all|customer)\b"],
}
LOOSE = {"no_interview", "hurry", "no_name", "unexpected", "reply_yes"}  # "no interview" is the sign itself
_COMPILED = {kind: [re.compile(p, re.I | re.M) for p in patterns] for kind, patterns in RULES.items()}
# "We will never ask you to pay a fee" must not count as asking for a fee
_NOT = re.compile(r"\b(?:never|not|no|don'?t|doesn'?t|won'?t|without|cannot|can'?t|isn'?t|aren'?t|any(?:one|body) (?:who|asking)|beware|scams?|fraud\w*)\b", re.I)


def make(kind: str, proof: str, by: str = "rule") -> Sign:
    points, title, why, source = KINDS[kind]
    return Sign(kind, title, why, points, " ".join(proof.split())[:220], source, by)


def read(text: str) -> list[Sign]:
    found = []
    text = re.sub(r"\b(rs|dr|prof|mr|ms|mrs)\.", r"\1 ", text, flags=re.I)  # these dots don't end a sentence
    for kind, patterns in _COMPILED.items():
        for match in (m for p in patterns for m in p.finditer(text)):
            start = max(text.rfind(ch, 0, match.start()) for ch in ".!?\n") + 1
            before = text[start : match.end()]
            denied = re.search(r"\b(?:never|beware|scams?)\b", before, re.I) if kind in LOOSE else _NOT.search(before)
            if not denied:
                found.append(make(kind, match.group()))
                break
    return found


def answer(signs: list[Sign], words: int, ai_read_it: bool) -> str:
    """Fixed sums decide, not the AI. What only the AI noticed can make us careful, but never call it a scam."""
    from_ai = min(3, sum(s.points for s in signs if s.by == "ai"))
    total = from_ai + sum(s.points for s in signs if s.by != "ai")
    if total >= 4:
        return "scam"
    if total >= 2:
        return "careful"
    # On unseen scams the fixed rules alone missed more than half, so without the AI we never say "no warning signs"
    return "clear" if ai_read_it and words >= 12 else "unsure"


NEXT = {
    "scam": ["Don't reply, pay, or open any links.", "If you already sent money, call your bank or payment app now and ask them to reverse it.", "Report it at reportfraud.ftc.gov."],
    "careful": ["Find the company's website yourself, not through this message.", "Ask their careers page or HR if this job and this person are real.", "Don't share ID, bank details or money until they confirm."],
    "clear": ["This isn't proof that it's real. Find the job on the company's own website.", "Never pay to get a job, whoever asks."],
    "unsure": ["Paste the whole message, with the sender's address or number if you have it.", "Until you know more, don't pay, click links or share private details."],
}


def as_json(sign: Sign) -> dict:
    return asdict(sign)
