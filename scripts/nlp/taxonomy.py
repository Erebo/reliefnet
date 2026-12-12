"""
ReliefNet NLP — Label Taxonomy and Linguistic Resources.

Defines the target label space (needs, severity, urgency, units) and the
Banglish/Bangla surface-form inventories used by the dataset generator.

Provenance for every surface form below:
  * canonical:data/institutions   — a name present in the project's own data files
  * canonical:data/boundaries     — a name present in the project's own data files
  * linguistic:calque              — standard English->Banglish calque widely used
  * linguistic:bangla              — standard Bangla lexeme
  * linguistic:phonetic           — phonetically plausible Bangla-in-Latin spelling
  * linguistic:typo                — deliberate near-miss spelling variant
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

# ---------------------------------------------------------------------------
# Need categories
# ---------------------------------------------------------------------------
# Labels are aligned with the existing backend contract in
# backend/app/schemas/sms.py -> SMSParseResult.need_types, so the trained
# model can drop straight into the production pipeline.
NEED_CATEGORIES: List[str] = [
    "Food",
    "Water",
    "Medicine",
    "Boat Rescue",
    "Shelter",
]

# Surface forms per need category.  Each entry is
#   (surface_form, provenance)
NEED_SURFACE_FORMS: Dict[str, List[Tuple[str, str]]] = {
    "Food": [
        ("খাবার", "linguistic:bangla"),
        ("খাবারের", "linguistic:bangla"),
        ("খাদ্য", "linguistic:bangla"),
        ("চাল", "linguistic:bangla"),
        ("ডাল", "linguistic:bangla"),
        ("গম", "linguistic:bangla"),
        ("শুকনো খাবার", "linguistic:bangla"),
        ("শুকনো খাবারের", "linguistic:bangla"),
        ("ত্রাণ খাবার", "linguistic:bangla"),
        ("রেশন", "linguistic:bangla"),
        ("খাবার লাগবে", "linguistic:bangla"),
        ("khabar", "linguistic:calque"),
        ("khabar lagbe", "linguistic:calque"),
        ("khabar dorkar", "linguistic:calque"),
        ("khabar lagbche", "linguistic:typo"),
        ("khaber", "linguistic:typo"),
        ("food", "linguistic:calque"),
        ("rations", "linguistic:calque"),
        ("ration", "linguistic:calque"),
        ("rice", "linguistic:calque"),
        ("chaal", "linguistic:calque"),
        ("daal", "linguistic:calque"),
        ("gum", "linguistic:calque"),
        ("shukno khabar", "linguistic:calque"),
        ("khabar chai", "linguistic:calque"),
    ],
    "Water": [
        ("পানি", "linguistic:bangla"),
        ("পানির", "linguistic:bangla"),
        ("পানির উপকরণ", "linguistic:bangla"),
        ("বিশুদ্ধ পানি", "linguistic:bangla"),
        ("পানি চাই", "linguistic:bangla"),
        ("পানি লাগবে", "linguistic:bangla"),
        ("জল", "linguistic:bangla"),
        ("পানি নেই", "linguistic:bangla"),
        ("পানি নেই", "linguistic:bangla"),
        ("pani", "linguistic:calque"),
        ("pani lagbe", "linguistic:calque"),
        ("pani dorkar", "linguistic:calque"),
        ("bishuddho pani", "linguistic:calque"),
        ("clean water", "linguistic:calque"),
        ("drinking water", "linguistic:calque"),
        ("paani", "linguistic:typo"),
        ("pany", "linguistic:typo"),
        ("b potable water", "linguistic:typo"),
        ("pani nei", "linguistic:calque"),
        ("jol", "linguistic:calque"),
    ],
    "Medicine": [
        ("ঔষধ", "linguistic:bangla"),
        ("ঔষধের", "linguistic:bangla"),
        ("ঔষধপত্র", "linguistic:bangla"),
        ("ডাক্তার", "linguistic:bangla"),
        ("স্যালাইন", "linguistic:bangla"),
        ("জরুরী চিকিৎসা", "linguistic:bangla"),
        ("চিকিৎসা", "linguistic:bangla"),
        ("ওষুধ", "linguistic:bangla"),
        ("oshud", "linguistic:calque"),
        ("oshud lagbe", "linguistic:calque"),
        ("oshud dorkar", "linguistic:calque"),
        ("osud", "linguistic:typo"),
        ("daktar", "linguistic:calque"),
        ("doctor dorkar", "linguistic:calque"),
        ("saline", "linguistic:calque"),
        ("medicine", "linguistic:calque"),
        ("medical", "linguistic:calque"),
        ("treatment", "linguistic:calque"),
        ("chikitasa", "linguistic:calque"),
        ("oshud poribort", "linguistic:calque"),
    ],
    "Boat Rescue": [
        ("নৌকা", "linguistic:bangla"),
        ("নৌকার", "linguistic:bangla"),
        ("বোট", "linguistic:bangla"),
        ("উদ্ধার", "linguistic:bangla"),
        ("উদ্ধার নৌকা", "linguistic:bangla"),
        ("পানিবন্দী", "linguistic:bangla"),
        ("পানিবন্দী হয়ে", "linguistic:bangla"),
        ("আটকে", "linguistic:bangla"),
        ("স্পিডবোট", "linguistic:bangla"),
        ("ট্রলার", "linguistic:bangla"),
        ("বাঁচান", "linguistic:bangla"),
        ("নৌকা পাঠান", "linguistic:bangla"),
        ("nokua", "linguistic:calque"),
        ("noka", "linguistic:calque"),
        ("boat", "linguistic:calque"),
        ("boat lagbe", "linguistic:calque"),
        ("boat pathate hobe", "linguistic:calque"),
        ("udhyar", "linguistic:calque"),
        ("rescue", "linguistic:calque"),
        ("trapped", "linguistic:calque"),
        ("panibondi", "linguistic:calque"),
        ("panibondi", "linguistic:typo"),
        ("speedboat", "linguistic:calque"),
        ("atke achi", "linguistic:calque"),
        ("bachate", "linguistic:calque"),
    ],
    "Shelter": [
        ("আশ্রয়", "linguistic:bangla"),
        ("আশ্রয়ের", "linguistic:bangla"),
        ("আশ্রয় লাগবে", "linguistic:bangla"),
        ("তাঁবু", "linguistic:bangla"),
        ("পলিথিন", "linguistic:bangla"),
        ("ঘর লাগবে", "linguistic:bangla"),
        ("ashroy", "linguistic:calque"),
        ("ashroy lagbe", "linguistic:calque"),
        ("ashroy dorkar", "linguistic:calque"),
        ("asroy", "linguistic:typo"),
        ("shelter", "linguistic:calque"),
        ("tent", "linguistic:calque"),
        ("tarp", "linguistic:calque"),
        ("polithin", "linguistic:calque"),
        ("tabu", "linguistic:calque"),
        ("ghar lagbe", "linguistic:calque"),
    ],
}

# ---------------------------------------------------------------------------
# Severity / urgency cues
# ---------------------------------------------------------------------------
SEVERITY_CLASSES: List[str] = ["MODERATE", "SEVERE", "CRITICAL"]

# Cues that, on their own, indicate a life-safety emergency.
CRITICAL_CUES: List[Tuple[str, str]] = [
    ("পানিবন্দী", "linguistic:bangla"),
    ("পানিবন্ধী", "linguistic:typo"),
    ("জরুরী", "linguistic:bangla"),
    ("জরুরি", "linguistic:bangla"),
    ("জরুরি সাহায্য", "linguistic:bangla"),
    ("উদ্ধার", "linguistic:bangla"),
    ("বাঁচান", "linguistic:bangla"),
    ("সাহায্য দরকার", "linguistic:bangla"),
    ("জান বাঁচান", "linguistic:bangla"),
    ("অন্ধকার", "linguistic:bangla"),
    ("শেষ আশায়", "linguistic:bangla"),
    ("panibondi", "linguistic:calque"),
    ("jaldi", "linguistic:calque"),
    ("jodroi", "linguistic:typo"),
    ("urgent", "linguistic:calque"),
    ("emergency", "linguistic:calque"),
    ("trapped", "linguistic:calque"),
    ("rescue", "linguistic:calque"),
    ("help", "linguistic:calque"),
    ("sahayya", "linguistic:calque"),
    ("janno bachan", "linguistic:calque"),
    ("critical", "linguistic:calque"),
    ("danger", "linguistic:calque"),
    ("atke ache", "linguistic:calque"),
    ("buj boshe", "linguistic:calque"),
    ("majhe majhe", "linguistic:calque"),
]

# Cues indicating a serious but non-immediate-life-safety situation.
SEVERE_CUES: List[Tuple[str, str]] = [
    ("বন্যা", "linguistic:bangla"),
    ("পানি বেড়েছে", "linguistic:bangla"),
    ("পানি বাড়ছে", "linguistic:bangla"),
    ("পানি উঠেছে", "linguistic:bangla"),
    ("বিশুদ্ধ পানি নেই", "linguistic:bangla"),
    ("খাবার শেষ", "linguistic:bangla"),
    ("বন্যা", "linguistic:bangla"),
    ("bonnya", "linguistic:calque"),
    ("pani boroche", "linguistic:calque"),
    ("pani bareche", "linguistic:calque"),
    ("pani useche", "linguistic:calque"),
    ("pani uthese", "linguistic:calque"),
    ("khabar sesh", "linguistic:calque"),
    ("dorkar", "linguistic:calque"),
    ("need", "linguistic:calque"),
    ("problem", "linguistic:calque"),
    ("situation", "linguistic:calque"),
]

# ---------------------------------------------------------------------------
# Household / people expressions
# ---------------------------------------------------------------------------
HOUSEHOLD_MARKERS: List[Tuple[str, str]] = [
    ("পরিবার", "linguistic:bangla"),
    ("পরিবারের", "linguistic:bangla"),
    ("ঘর", "linguistic:bangla"),
    ("টাকার", "linguistic:typo"),
    ("poribar", "linguistic:calque"),
    ("poribar", "linguistic:calque"),
    ("family", "linguistic:calque"),
    ("families", "linguistic:calque"),
    ("famili", "linguistic:typo"),
    ("household", "linguistic:calque"),
    ("households", "linguistic:calque"),
    ("ghar", "linguistic:calque"),
]

PEOPLE_MARKERS: List[Tuple[str, str]] = [
    ("জন", "linguistic:bangla"),
    ("মানুষ", "linguistic:bangla"),
    ("লোক", "linguistic:bangla"),
    ("people", "linguistic:calque"),
    ("person", "linguistic:calque"),
    ("persons", "linguistic:calque"),
    ("jon", "linguistic:calque"),
    ("manush", "linguistic:calque"),
    ("lok", "linguistic:calque"),
]

# ---------------------------------------------------------------------------
# Depth of water expressions
# ---------------------------------------------------------------------------
DEPTH_MARKERS: List[Tuple[str, str]] = [
    ("ফুট", "linguistic:bangla"),
    ("ফুট উচ্চ", "linguistic:bangla"),
    ("পা", "linguistic:bangla"),
    ("চার পা", "linguistic:bangla"),
    ("ft", "linguistic:calque"),
    ("feet", "linguistic:calque"),
    ("foot", "linguistic:calque"),
    ("pata", "linguistic:calque"),
    ("chaa pa", "linguistic:calque"),
]

# ---------------------------------------------------------------------------
# Connectors / discourse markers (used to compose fluent, varied sentences)
# ---------------------------------------------------------------------------
CONNECTORS = [
    ",", " -", ".", "!", "।", ";",
    " আর", " এবং", " ও", " তবে", " কিন্তু",
    " আর", " এবং",
    " ar", " o", " ebong", " but", " however",
    " ar", " o", " r",
    " please", " please", " kindly",
    " দয়া করে", " দয়া করে",
    " asap", " quickly", " fast",
    " দ্রুত", " শীঘ্রই",
    " dhrut", " jaldi",
    " dhaka", " ok", " thik ache",
    " আমাদের এলাকায়", " আমাদের", " এখানে", " এই এলাকায়",
    " amar elakay", " amar", " ekhane", " ei elakay",
    " our area", " our", " here", " in this area",
    " সবাই", " সবার", " আমার পরিবার",
    " shobai", " amader",
    " বাড়িতে", " বাড়িতে",
    " barite", " ghore",
    " আমাদের বাড়িতে", " ঘরে",
    " amar barite", " ghore",
]

OPENERS = [
    "জরুরী সাহায্য দরকার!",
    "আমাদের এলাকায় পানি বেড়েছে।",
    "সাহায্য চাই।",
    "বিপদ! বিপদ!",
    "Urgent help required.",
    "We need help here.",
    "Please help us.",
    "SOS.",
    "এই মেসেজটা দেখবেন।",
    "এই মেসেজটা দেখেন",
    "Emergency message.",
    "Help needed urgently.",
    "আমরা বন্যায় আটকে আছি।",
    "We are stuck in the flood.",
]

# Filler phrases that carry no label signal but must appear in training data
# so the model does not over-fit to clean template sentences.
FILLERS = [
    "আপনারা দ্রুত আসুন",
    "আমরা অপেক্ষায় আছি",
    "আপনাদের সাহায্য দরকার",
    "please come quickly",
    "we are waiting",
    "we need help",
    "ধন্যবাদ",
    "thank you",
    "আশা করি সাহায্য আসবে",
    "hope you will help",
    "এই নম্বরে কল করুন",
    "call this number",
    "জরুরি প্রয়োজন",
    "immediate need",
    "বিশেষ জরুরি",
    "no delay please",
    "দেরি না করে",
    "এইটা আজকে দরকার",
    "needed today",
    "সকালের দিকে",
    "in the morning",
    "গতকাল থেকে",
    "since yesterday",
    "yesterday the water",
    "২ দিন ধরে",
    "2 din dhore",
    "since 2 days",
]

# Landmark reference frames — "school er front", "college er pase".
LANDMARK_FRAMES: List[Tuple[str, str]] = [
    ("school er front", "linguistic:calque"),
    ("school er front e", "linguistic:calque"),
    ("school er pase", "linguistic:calque"),
    ("college er pase", "linguistic:calque"),
    ("college er front", "linguistic:calque"),
    ("madrasa er pase", "linguistic:calque"),
    ("bazar er passe", "linguistic:calque"),
    ("hat er dike", "linguistic:calque"),
    ("আমাদের বাজারের পাশে", "linguistic:bangla"),
    ("স্কুলের সামনে", "linguistic:bangla"),
    ("কলেজের পাশে", "linguistic:bangla"),
    ("বাজারের পাশে", "linguistic:bangla"),
    ("near the school", "linguistic:calque"),
    ("near the college", "linguistic:calque"),
    ("by the bazar", "linguistic:calque"),
    ("beside the market", "linguistic:calque"),
    ("in front of the school", "linguistic:calque"),
    ("amar bazarer dike", "linguistic:calque"),
    ("school er samne", "linguistic:calque"),
    ("college er samne", "linguistic:calque"),
]

# Relative deictic references that carry no administrative name at all.
# These produce label upazila=None and force the model to output "unknown"
# rather than hallucinating a location — a behaviour the current regex
# parser gets wrong by defaulting to Sonagazi.
DEICTIC_REFERENCES: List[Tuple[str, str]] = [
    ("আমাদের এলাকায়", "linguistic:bangla"),
    ("এই এলাকায়", "linguistic:bangla"),
    ("এখানে", "linguistic:bangla"),
    ("এলাকায়", "linguistic:bangla"),
    ("গ্রামে", "linguistic:bangla"),
    ("আমাদের গ্রামে", "linguistic:bangla"),
    ("amar elakay", "linguistic:calque"),
    ("amar elaka te", "linguistic:calque"),
    ("ei elakay", "linguistic:calque"),
    ("ekhane", "linguistic:calque"),
    ("our area", "linguistic:calque"),
    ("our village", "linguistic:calque"),
    ("in this area", "linguistic:calque"),
    ("here", "linguistic:calque"),
    ("my area", "linguistic:calque"),
    ("আমার এলাকায়", "linguistic:bangla"),
    ("এই গ্রামে", "linguistic:bangla"),
]


# ---------------------------------------------------------------------------
# Typo generators — applied on top of a surface form to create realistic
# near-misses that the regex parser cannot match.
# ---------------------------------------------------------------------------

# QWERTY adjacency table for single-key slips.
_QWERTY_NEIGHBOURS: Dict[str, str] = {
    "a": "qwsz", "b": "vghn", "c": "xdfv", "d": "serfcx", "e": "wsdr",
    "f": "drtgvc", "g": "ftyhbv", "h": "gyujnb", "i": "ujko", "j": "huikmn",
    "k": "jiolm", "l": "kop", "m": "njk", "n": "bhjm", "o": "iklp",
    "p": "ol", "q": "wa", "r": "edft", "s": "awedxz", "t": "rfgy",
    "u": "yhji", "v": "cfgb", "w": "qase", "x": "zsdc", "y": "tghu",
    "z": "asx",
}

# Bangla-influenced letter confusions (Banglish writers often substitute).
_BANGLISH_CONFUSION: List[Tuple[str, str]] = [
    ("s", "sh"), ("sh", "s"), ("ch", "c"), ("c", "ch"), ("j", "jh"),
    ("v", "b"), ("b", "v"), ("z", "j"), ("kh", "k"), ("gh", "g"),
    ("ph", "f"), ("f", "ph"), ("th", "t"), ("d", "dh"), ("n", "n"),
]


@dataclass
class LabelSpec:
    """The full annotation for one generated example."""

    location_canonical: str
    location_level: str
    location_context: str
    division: str = ""
    district: str = ""
    upazila: str = ""
    union: str = ""
    lat: float | None = None
    lon: float | None = None
    needs: List[str] = None  # type: ignore[assignment]
    severity: str = "MODERATE"
    households: int | None = None
    people: int | None = None
    is_trapped: bool = False
    location_confidence: str = "HIGH"
    phenomena: List[str] = None  # type: ignore[assignment]
    location_surface_form: str = ""
    need_surface_forms: Dict[str, str] = None  # type: ignore[assignment]
    household_surface: str = ""
    people_surface: str = ""

    def to_dict(self) -> Dict:
        return {
            "location": {
                "canonical": self.location_canonical,
                "level": self.location_level,
                "context_label": self.location_context,
                "division": self.division or None,
                "district": self.district or None,
                "upazila": self.upazila or None,
                "union": self.union or None,
                "lat": self.lat,
                "lon": self.lon,
            },
            "needs": list(self.needs or []),
            "severity": self.severity,
            "households": self.households,
            "people": self.people,
            "is_trapped": self.is_trapped,
            "location_confidence": self.location_confidence,
            "phenomena": list(self.phenomena or []),
        }
