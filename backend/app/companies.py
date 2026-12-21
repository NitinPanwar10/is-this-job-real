"""Companies that scammers often pretend to be, with the websites they really use."""
import re

OFFICIAL: dict[str, set[str]] = {
    "Amazon": {"amazon.com", "amazon.jobs", "amazon.in", "amazon.co.uk", "aws.com"}, "Google": {"google.com", "googlemail.com", "withgoogle.com"}, "Microsoft": {"microsoft.com"}, "Apple": {"apple.com"},
    "Meta": {"meta.com", "fb.com", "facebook.com", "metacareers.com"}, "Netflix": {"netflix.com"}, "Nvidia": {"nvidia.com"}, "Tesla": {"tesla.com"}, "Walmart": {"walmart.com"}, "Target": {"target.com"}, "Costco": {"costco.com"},
    "Temu": {"temu.com"}, "TikTok": {"tiktok.com", "bytedance.com"}, "Shopify": {"shopify.com"}, "FedEx": {"fedex.com"}, "UPS": {"ups.com"}, "DHL": {"dhl.com"}, "USPS": {"usps.com", "usps.gov"},
    "Deloitte": {"deloitte.com"}, "Accenture": {"accenture.com"}, "KPMG": {"kpmg.com", "kpmg.us"}, "PwC": {"pwc.com"}, "Infosys": {"infosys.com"}, "Wipro": {"wipro.com"}, "Cognizant": {"cognizant.com"}, "TCS": {"tcs.com"}, "Capgemini": {"capgemini.com"}, "IBM": {"ibm.com"}, "Oracle": {"oracle.com"}, "Salesforce": {"salesforce.com"}, "Adobe": {"adobe.com"}, "Intel": {"intel.com"}, "Cisco": {"cisco.com"}, "Qualcomm": {"qualcomm.com"}, "Uber": {"uber.com"}, "Airbnb": {"airbnb.com"}, "Stripe": {"stripe.com"}, "Spotify": {"spotify.com"}, "PayPal": {"paypal.com"},
    "JPMorgan": {"jpmorgan.com", "jpmorganchase.com", "jpmchase.com", "chase.com"}, "Goldman Sachs": {"gs.com", "goldmansachs.com"}, "Morgan Stanley": {"morganstanley.com"}, "Bank of America": {"bofa.com", "bankofamerica.com"}, "Wells Fargo": {"wellsfargo.com"}, "Citi": {"citi.com"}, "Capital One": {"capitalone.com"}, "Visa": {"visa.com"}, "Mastercard": {"mastercard.com"}, "American Express": {"aexp.com", "americanexpress.com"},
    "Boeing": {"boeing.com"}, "Lockheed Martin": {"lmco.com", "lockheedmartin.com"}, "Pfizer": {"pfizer.com"}, "Moderna": {"modernatx.com"}, "CVS": {"cvs.com", "cvshealth.com"}, "UnitedHealth": {"uhg.com", "unitedhealthgroup.com", "optum.com"}, "Coca-Cola": {"coca-cola.com"}, "Pepsi": {"pepsico.com", "pepsi.com"}, "Nike": {"nike.com"}, "Disney": {"disney.com"}, "Starbucks": {"starbucks.com"},
    "Robert Half": {"roberthalf.com"}, "Randstad": {"randstad.com", "randstadusa.com"}, "Adecco": {"adecco.com", "adeccousa.com"}, "ManpowerGroup": {"manpowergroup.com", "manpower.com"}, "Indeed": {"indeed.com"}, "LinkedIn": {"linkedin.com"}, "ZipRecruiter": {"ziprecruiter.com"}, "Handshake": {"joinhandshake.com"},
}
# These are ordinary words too, so only an exact capital letter counts, and never as part of a website name
WORDS = {"Target", "Visa", "Meta", "Apple", "Indeed", "Intel", "UPS", "Oracle", "Shopify", "Stripe", "Citi", "TCS", "Handshake"}
_CLAIM = r"(?:\b(?:at|from|with|join|for|of|behalf of)\s+(?:the\s+)?|^\W*)"


def mentioned(text: str) -> str:
    """The company this message says it comes from, if it's one we know."""
    for name in OFFICIAL:
        flags = 0 if name in WORDS else re.I
        word = rf"\b{re.escape(name)}\b"
        near = rf"(?:{_CLAIM}{word}|{word}(?:'s)?\s+(?:HR|hiring|recruit\w*|talent|careers?|human resources|team|inc|internship)\b)"
        if re.search(near, text, flags | re.M):
            return name
    return ""


def imitates(site: str) -> str:
    """The company whose name is hidden inside a website that isn't theirs, like amazon-careers-hr.com."""
    if any(site in sites for sites in OFFICIAL.values()):
        return ""
    label = site.split(".")[0]
    plain = label.translate(str.maketrans("0135", "oies"))
    parts = set(re.split(r"[-_]", plain))
    for name, sites in OFFICIAL.items():
        key = re.sub(r"\W", "", name).lower()
        job = r"(?:careers?|jobs?|hr|hiring|recruit\w*|talent|work|remote|interns?|internships?|offers?|online|team|corp|inc|usa?|staffing|employment|onboarding|support)"
        if name not in WORDS and len(key) > 4 and plain == key and label != key:
            return name
        if (key in parts and len(parts) > 1 and any(re.fullmatch(job, p) for p in parts - {key})) or re.fullmatch(rf"{key}{job}|{job}{key}", plain):
            return name
        if len(key) > 5 and name not in WORDS and _one_typo(plain, key):
            return name
    return ""


def _one_typo(a: str, b: str) -> bool:
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        wrong = [i for i in range(len(a)) if a[i] != b[i]]
        return len(wrong) == 1 or (len(wrong) == 2 and wrong[1] == wrong[0] + 1 and a[wrong[0]] == b[wrong[1]] and a[wrong[1]] == b[wrong[0]])
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))
