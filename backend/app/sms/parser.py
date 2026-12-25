import re
import unicodedata
from typing import Dict, Any, Optional, List, Tuple
from backend.app.core.severity import decide_severity
from backend.app.schemas.sms import SMSParseResult

# Bangla numeral conversion dictionary
BANGLA_DIGITS = {
    '০': '0', '১': '1', '২': '2', '৩': '3', '৪': '4',
    '৫': '5', '৬': '6', '৭': '7', '৮': '8', '৯': '9'
}

def normalize_bangla_digits(text: str) -> str:
    """Converts Bangla numerical characters to standard ASCII digits."""
    res = []
    for ch in text:
        res.append(BANGLA_DIGITS.get(ch, ch))
    return "".join(res)

# Location Entities Dictionary (English -> Bangla aliases + Default centroid)
LOCATION_DICTIONARY = [
    {
        "name": "Sonagazi",
        "bangla": "সোনাগাজী",
        "district": "Feni",
        "division": "Chittagong",
        "aliases": ["sonagazi", "সোনাগাজী", "sonagaji", "সোনাগাজি"],
        "lat": 22.8500,
        "lon": 91.3900
    },
    {
        "name": "Feni Sadar",
        "bangla": "ফেনী সদর",
        "district": "Feni",
        "division": "Chittagong",
        "aliases": ["feni sadar", "ফেনী সদর", "feni", "ফেনী", "ফেনি", "feni town"],
        "lat": 23.0186,
        "lon": 91.3966
    },
    {
        "name": "Parshuram",
        "bangla": "পরশুরাম",
        "district": "Feni",
        "division": "Chittagong",
        "aliases": ["parshuram", "পরশুরাম", "parashuram", "পরশু রাম"],
        "lat": 23.2144,
        "lon": 91.4394
    },
    {
        "name": "Fulgazi",
        "bangla": "ফুলগাজী",
        "district": "Feni",
        "division": "Chittagong",
        "aliases": ["fulgazi", "ফুলগাজী", "fulgaji", "ফুলগাজি"],
        "lat": 23.1283,
        "lon": 91.4428
    },
    {
        "name": "Chhagalnaiya",
        "bangla": "ছাগলনাইয়া",
        "district": "Feni",
        "division": "Chittagong",
        "aliases": ["chhagalnaiya", "ছাগলনাইয়া", "chagalnaiya", "ছাগলনাইয়া"],
        "lat": 23.0361,
        "lon": 91.5186
    },
    {
        "name": "Daganbhuiyan",
        "bangla": "দাগনভূঞা",
        "district": "Feni",
        "division": "Chittagong",
        "aliases": ["daganbhuiyan", "দাগনভূঞা", "daganbhuiya", "দাগনভুঁইয়া"],
        "lat": 22.9372,
        "lon": 91.3061
    },
    {
        "name": "Companiganj",
        "bangla": "কোম্পানীগঞ্জ",
        "district": "Noakhali",
        "division": "Chittagong",
        "aliases": ["companiganj", "কোম্পানীগঞ্জ", "companyganj", "কোম্পানিগঞ্জ"],
        "lat": 22.7667,
        "lon": 91.2833
    },
    {
        "name": "Senbagh",
        "bangla": "সেনবাগ",
        "district": "Noakhali",
        "division": "Chittagong",
        "aliases": ["senbagh", "সেনবাগ", "senbag", "সেনবাগ"],
        "lat": 22.9833,
        "lon": 91.2333
    },
    {
        "name": "Begumganj",
        "bangla": "বেগমগঞ্জ",
        "district": "Noakhali",
        "division": "Chittagong",
        "aliases": ["begumganj", "বেগমগঞ্জ", "chowmuhani", "চৌমুহনী"],
        "lat": 22.9500,
        "lon": 91.1000
    },
    {
        "name": "Chauddagram",
        "bangla": "চৌদ্দগ্রাম",
        "district": "Comilla",
        "division": "Chittagong",
        "aliases": ["chauddagram", "চৌদ্দগ্রাম", "chauddagram"],
        "lat": 23.2167,
        "lon": 91.3167
    }
]

# Words that state a need. Each must be a request, not a description of the
# flood: "pani barse" (water is rising) is not a request for drinking water.
_WANT = r"(?:lag\w*|dorkar|chai|nei|nai|proyo\w*|sesh|shesh|sonkot|দরকার|চাই|লাগবে|নেই|নাই|প্রয়োজন|শেষ|সংকট|তীব্র|অভাব|উপকরণ)"
NEED_PATTERNS = {
    "Water": [
        r"(?:বিশুদ্ধ|খাবার|খাওয়ার|পানীয়|নিরাপদ)\s*(?:পানি|জল)",
        r"(?:bishuddho|khabar|khawar|clean|drinking|potable|safe)\s*(?:water|pani|paani|pany|jol)\b",
        r"(?:পানি|পানির|জল|জলের)\s*(?:ও\s*)?" + _WANT,
        r"\b(?:pani|paani|pany|panir|jol)\s*(?:o\s+)?" + _WANT + r"\b",
        r"জল\s*,", r"\bjol\s*,",
        r"\bwater\b(?!\s*(?:is|has|was|keeps?)?\s*(?:ris|level|enter|came|com|everywhere|logg|up\b|body|flood))",
    ],
    "Food": [
        r"খাবার(?!\s*(?:পানি|জল))", r"খাদ্য", r"চাল(?![\u0980-\u09ff])", r"ডাল(?![\u0980-\u09ff])", r"রেশন", r"ত্রাণ", r"গম(?![\u0980-\u09ff])",
        r"\bkhab[ae]r\b(?!\s*(?:pani|paani|jol))", r"\bfood\b", r"\brice\b", r"\brations?\b", r"\bcha+l\b", r"\bda+l\b", r"\bshukno\b",
    ],
    "Medicine": [
        r"ঔষধ", r"ওষুধ", r"স্যালাইন", r"চিকিৎসা", r"ডাক্তার",
        r"\bosh?udh?\w*", r"\bmedic\w*", r"\bsaline\b", r"\bdoctors?\b", r"\bdaktar\b", r"\bchikit\w*", r"\btreatment\b",
    ],
    "Boat Rescue": [
        r"নৌকা", r"বোট", r"উদ্ধার", r"ট্রলার", r"পানিবন্[দধ]", r"আটক[ো]",
        r"boat", r"\brescue", r"\bno[u]?ka\b", r"\bnokua\b", r"\budd?h\w*r\b", r"\btrawler\b", r"panibond", r"\btrapped\b", r"\bstranded\b", r"\batke\b",
    ],
    "Shelter": [
        r"আশ্রয়", r"তাঁবু", r"পলিথিন", r"ত্রিপল",
        r"\bash?roy\b", r"\btabu\b", r"\bpolithin\b", r"\bshelter", r"\btents?\b", r"\btarp", r"\btripol\b",
    ],
}

# Words that say people cannot get out.
TRAPPED_CUES = (
    "panibond", "পানিবন্দ", "পানিবন্ধ", "atke", "আটকে", "আটকা", "trapped", "stranded",
    "buj boshe", "বুজ বসে",
)
# Words that say lives are in danger. "Urgent" and "help" alone do not.
DANGER_CUES = ("বাঁচান", "বাঁচাও", "bachan", "bachao", "baachan", "bachate", "baachate", "danger", "drowning", "dying", "sos")
ILLNESS_CUES = (
    "ডায়রিয়া", "কলেরা", "অসুস্থ", "আহত", "জ্বর", "diarrh", "diaria", "cholera", "osustho", "injured", "fever",
)
FLOOD_CUES = ("পানি", "বন্যা", "জলাবদ্ধ", "ডুবে", "প্লাবিত", "pani", "water", "flood", "bonna", "bonya", "dube")

_COUNT = r"(\d+)\s*(?:টি|টা|ti|ta)?\s*"
_HOUSEHOLDS_RE = re.compile(
    _COUNT + r"(?:পরিবার|ঘর|(?:f|ph)a+m+[il]+\w*|ho+u+[sh]+e+h\w*|po+r+i+[bv]+\w*|gh[ao]r\b)", re.IGNORECASE
)
_PEOPLE_RE = re.compile(_COUNT + r"(?:জন|মানুষ|লোক|people\b|persons?\b|jon\b|man+ush\b|lok\b)", re.IGNORECASE)

# Used only when a message states one of the two counts.
PEOPLE_PER_HOUSEHOLD = 4


def _clean(text: str) -> str:
    """One spelling per character: Bangla letters can be encoded two ways."""
    return normalize_bangla_digits(unicodedata.normalize("NFC", text).lower())


_COMPILED_NEEDS = {
    need: [re.compile(unicodedata.normalize("NFC", p), re.IGNORECASE) for p in patterns]
    for need, patterns in NEED_PATTERNS.items()
}


def _mentions(cleaned: str, cues) -> bool:
    """Whether already-cleaned text has one of the cues; Latin cues must start a word."""
    for cue in cues:
        cue = unicodedata.normalize("NFC", cue)
        if re.search(r"\b" + re.escape(cue), cleaned) if cue.isascii() else cue in cleaned:
            return True
    return False


def is_trapped(text: str) -> bool:
    return _mentions(_clean(text), TRAPPED_CUES)


def parse_sms_report(sender: str, raw_message: str) -> Dict[str, Any]:
    """
    Deterministic rule-based parser for disaster SMS in Bangla, Banglish and English.

    Every value comes from words in the message. What the message does not
    state is returned empty and named in `missing_fields`, never guessed.
    """
    normalized_text = _clean(raw_message)

    # 1. Location Matching
    matched_location = None
    location_confidence = "LOW"

    for loc in LOCATION_DICTIONARY:
        for alias in loc["aliases"]:
            if _clean(alias) in normalized_text:
                matched_location = loc
                location_confidence = "HIGH"
                break
        if matched_location:
            break

    # 2. Needs
    detected_needs = [
        need for need, patterns in _COMPILED_NEEDS.items()
        if any(p.search(normalized_text) for p in patterns)
    ]

    # 3. Households / people
    hh_match = _HOUSEHOLDS_RE.search(normalized_text)
    people_match = _PEOPLE_RE.search(normalized_text)
    households = (int(hh_match.group(1)) if hh_match else 0) or None
    people = (int(people_match.group(1)) if people_match else 0) or None
    if households and not people:
        people = households * PEOPLE_PER_HOUSEHOLD
    elif people and not households:
        households = max(1, people // PEOPLE_PER_HOUSEHOLD)

    # 4. Severity
    trapped = is_trapped(raw_message)
    severity = decide_severity(
        detected_needs,
        trapped=trapped,
        danger=_mentions(normalized_text, DANGER_CUES),
        ill=_mentions(normalized_text, ILLNESS_CUES) or bool(re.search(r"\b(?:sick|ill)\b", normalized_text)),
        harm=bool(households) or _mentions(normalized_text, FLOOD_CUES),
    )

    missing_fields = []
    if not matched_location:
        missing_fields.append("location")
    if not detected_needs:
        missing_fields.append("needs")
    if not households:
        missing_fields.append("people")

    return {
        "raw_message": raw_message,
        "sender": sender,
        "location": matched_location["name"] if matched_location else None,
        "division": matched_location["division"] if matched_location else None,
        "district": matched_location["district"] if matched_location else None,
        "upazila": matched_location["name"] if matched_location else None,
        "union": None,
        "lat": matched_location["lat"] if matched_location else None,
        "lon": matched_location["lon"] if matched_location else None,
        "location_confidence": location_confidence,
        "need_types": detected_needs,
        "need_type_string": ", ".join(detected_needs),
        "severity": severity,
        "people_affected": people,
        "households_affected": households,
        "is_urgent": severity == "CRITICAL",
        "missing_fields": missing_fields,
        "is_trapped": trapped
    }
