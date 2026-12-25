"""
ReliefNet — From the words naming a place to the place.

The model marks which words name a place. This finds what they refer to: the
project's own places first, then every district, upazila and union in the
country (data/boundaries/bangladesh_places.json). Spelling is compared by
sound, because "sonagaji", "Shonagazi" and "sonagazi te" are one place.

A name shared by several places is resolved only when the message also names
the district; otherwise nothing is returned, never a guess.
"""

import difflib
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

PLACES_FILE = Path(__file__).resolve().parents[3] / "data" / "boundaries" / "bangladesh_places.json"
# How alike two spellings must sound to be the same name.
MATCH_FLOOR = 0.80
# One wrong letter in a short word is often another word ("sadar", "Savar").
SHORT_MATCH_FLOOR = 0.86
# The best match must beat the best different place by this much.
MATCH_MARGIN = 0.04
_LEVELS = {"union": 0, "upazila": 1, "district": 2, "division": 3}

_WORDS_AFTER = {
    "te", "e", "er", "a", "theke", "upazila", "upozila", "upojela", "thana", "union", "zila", "jela", "district", "elaka",
    "elakay", "area", "bazar", "bazaar", "এর", "এ", "তে", "উপজেলা", "উপজেলায়", "থানা", "ইউনিয়ন", "ইউনিয়নে", "জেলা", "জেলায়",
    "এলাকা", "এলাকায়", "বাজার", "থেকে",
}
_BANGLA_ENDINGS = ("য়ের", "তে", "য়", "ের", "র", "ে")
_SOUNDS = [
    ("chh", "c"), ("ch", "c"), ("sh", "s"), ("ph", "f"), ("bh", "b"), ("gh", "g"), ("kh", "k"), ("jh", "j"), ("dh", "d"),
    ("th", "t"), ("ee", "i"), ("oo", "u"), ("ow", "a"), ("ou", "a"), ("au", "a"), ("v", "b"), ("w", "a"), ("z", "j"), ("y", "i"), ("q", "k"), ("o", "a"),
]
_BANGLA_SOUNDS = str.maketrans({"ী": "ি", "ূ": "ু", "ণ": "ন", "শ": "স", "ষ": "স", "য": "জ", "ঁ": None, "্": None, "ঙ": "ং", "ৈ": "ই", "ঞ": "ন"})


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    return " ".join(re.sub(r"[^\w\u0980-\u09ff]+", " ", text).split())


def _sound(text: str) -> str:
    text = _clean(text)
    for old, new in _SOUNDS:
        text = text.replace(old, new)
    text = text.replace(" ", "").translate(_BANGLA_SOUNDS)
    return re.sub(r"(.)\1+", r"\1", text)


def _spellings(span: str) -> List[str]:
    """The words as typed, then without case endings and words like "upazila"."""
    words = _clean(span).split()
    out = [" ".join(words)]
    while len(words) > 1 and words[-1] in _WORDS_AFTER:
        words.pop()
        out.append(" ".join(words))
    last = words[-1] if words else ""
    for ending in _BANGLA_ENDINGS:
        ending = unicodedata.normalize("NFC", ending)
        if last.endswith(ending) and len(last) - len(ending) >= 3:
            out.append(" ".join([*words[:-1], last[: -len(ending)]]))
    for ending in ("te", "er", "e"):
        if last.isascii() and last.endswith(ending) and len(last) - len(ending) >= 5:
            out.append(" ".join([*words[:-1], last[: -len(ending)]]))
    return [s for s in dict.fromkeys(out) if len(s) >= 3]


Place = Dict[str, Any]


def _place(level: str, name: str, division, district, upazila, union, lat, lon, own: bool) -> Place:
    return {
        "canonical": name, "level": level, "division": division, "district": district,
        "upazila": upazila, "union": union, "lat": lat, "lon": lon, "own": own,
    }


@lru_cache(maxsize=1)
def _index() -> Tuple[Dict[str, List[Place]], Dict[str, List[Place]], Dict[str, List[Place]]]:
    """(places by exact spelling, places by sound, unions outside the project by exact spelling)."""
    exact: Dict[str, List[Place]] = {}
    sounds: Dict[str, List[Place]] = {}
    other_unions: Dict[str, List[Place]] = {}

    def add(place: Place, names: Iterable[str], by_sound: bool = True) -> None:
        for name in names:
            key = _clean(name)
            if len(key) < 3:
                continue
            for table, k in ((exact, key), (sounds, _sound(name))) if by_sound else ((other_unions, key),):
                bucket = table.setdefault(k, [])
                if place not in bucket:
                    bucket.append(place)

    from scripts.nlp.gazetteer import get_gazetteer

    known: Dict[Tuple, Place] = {}
    for r in get_gazetteer():
        if r.level == "landmark":
            continue
        place = _place(r.level, r.canonical, r.division, r.district, r.upazila, r.union, r.lat, r.lon, True)
        add(place, [r.canonical, *r.aliases])
        known.setdefault((r.level, _sound(r.canonical), r.district), place)
    if PLACES_FILE.exists():
        data = json.loads(PLACES_FILE.read_text(encoding="utf-8"))
        division_of = {row[0]: row[2] for row in data["districts"]}
        # A place the project already has keeps its record and gains these spellings.
        for name, bangla, division, lat, lon, other in data["districts"]:
            own = known.get(("district", _sound(name), name))
            add(own or _place("district", name, division, name, None, None, lat, lon, False), [name, bangla, *other])
        for name, bangla, district, lat, lon in data["upazilas"]:
            own = known.get(("upazila", _sound(name), district))
            add(own or _place("upazila", name, division_of[district], district, name, None, lat, lon, False), [name, bangla])
        for name, bangla, upazila, district, lat, lon in data["unions"]:
            own = known.get(("union", _sound(name), district))
            add(own or _place("union", name, division_of[district], district, upazila, name, lat, lon, False), [name, bangla], by_sound=bool(own))
    return exact, sounds, other_unions


def _candidates(span: str) -> List[Place]:
    exact, sounds, other_unions = _index()
    # There are 4,500 unions, many named like a better known upazila, so they come last.
    for table, key in ((exact, str), (sounds, _sound), (other_unions, str)):
        for spelling in _spellings(span):
            if key(spelling) in table:
                return table[key(spelling)]
    best: Dict[str, float] = {}
    for spelling in _spellings(span):
        heard = _sound(spelling)
        if len(heard) < 4:
            continue
        for near in difflib.get_close_matches(heard, sounds, n=6, cutoff=MATCH_FLOOR):
            # People misspell the middle and end of a name far more than its first letter.
            score = difflib.SequenceMatcher(None, heard, near).ratio() - (0 if near[0] == heard[0] else 0.08)
            if len(heard) >= 6 or score >= SHORT_MATCH_FLOOR:
                best[near] = max(best.get(near, 0), score)
    ranked = sorted(best, key=lambda k: (-best[k], not sounds[k][0]["own"]))
    if not ranked or best[ranked[0]] < MATCH_FLOOR:
        return []
    top = sounds[ranked[0]]
    for other in ranked[1:]:
        if best[ranked[0]] - best[other] < MATCH_MARGIN and not (top[0]["own"] or sounds[other][0] in top):
            return []
    return top


def _named_in(span: str) -> List[List[Place]]:
    """
    The places a marked span names. Usually one, but the model can mark a word
    too many ("gowainghat jaoar") or two names as one ("কুড়িগ্রামের চিলমারীতে").
    """
    exact, sounds, _ = _index()
    if not any(key(s) in table for s in _spellings(span) for table, key in ((exact, str), (sounds, _sound))):
        words = _clean(span).split()
        for size in range(len(words) - 1, 0, -1):
            found = []
            for at in range(len(words) - size + 1):
                for s in _spellings(" ".join(words[at:at + size])):
                    places = exact.get(s) or sounds.get(_sound(s)) if len(s) >= 4 else None
                    if places:
                        found.append(places)
                        break
            if found:
                return found
    whole = _candidates(span)
    return [whole] if whole else []


def find_place(spans: Iterable[str]) -> Optional[Place]:
    """The most specific place the spans name together, or None."""
    named = [places for span in spans for places in _named_in(span)]
    if not named:
        return None
    # A district (or division) named anywhere narrows down the other names.
    districts = {p["district"] for places in named for p in places if p["level"] == "district"}
    if len(districts) == 1:
        named = [[p for p in places if p["district"] in districts] or places for places in named]
    settled = []
    for places in named:
        own = [p for p in places if p["own"]]
        pool = own or places
        level = max(_LEVELS[p["level"]] for p in pool)
        # "Feni" alone is the district; "Noakhali" is not Noakhali Sadar.
        top = [p for p in pool if _LEVELS[p["level"]] == level]
        if level == 3 and any(p["level"] == "district" for p in pool):
            top = [p for p in pool if p["level"] == "district"]
        if len({(p["district"], p["upazila"], p["union"]) for p in top}) == 1 or (own and len(top) >= 1 and len({p["district"] for p in top}) == 1):
            settled.append(top[0])
    if not settled:
        return None
    return min(settled, key=lambda p: _LEVELS[p["level"]])
