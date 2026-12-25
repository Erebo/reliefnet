"""
ReliefNet NLP — Training messages.

Two sources, mixed afresh every epoch:

  * data/nlp/messages/train.jsonl: messages written by an LLM the way people
    type, labelled with the facts they state
  * messages assembled from scripts/nlp/phrases.py, which supply every place
    name in the country, any number, and statements that are not needs

Both get new place names, numbers and typing mistakes each time they are used.
"""

from __future__ import annotations

import json
import random
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from scripts.nlp.phrases import BANKS, COUNTS, NUMBER_WORDS, PLACES, UNNAMED

REPO_ROOT = Path(__file__).resolve().parents[2]
MESSAGES_DIR = REPO_ROOT / "data" / "nlp" / "messages"
PLACES_FILE = REPO_ROOT / "data" / "boundaries" / "bangladesh_places.json"

# Facts the model decides about a whole message, in output order.
CLUES = ["Water", "Food", "Medicine", "Boat Rescue", "Shelter", "trapped", "danger", "ill", "flood"]
NEEDS = CLUES[:5]
_FLAG = dict(zip("WFMBSTDIL", CLUES))
# What each word can be tagged as.
TAGS = ["O", "B-PLACE", "I-PLACE", "B-HOUSEHOLDS", "I-HOUSEHOLDS", "B-PEOPLE", "I-PEOPLE"]
IGNORE = -100

_BANGLA_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")

# What a phrase that reports no need rules out saying alongside it.
_RULES_OUT = [
    ("F", ("খাবার আছে", "খাবার লাগবে না", "চাল ডাল পেয়েছি", "khabar ache", "khabar lagbe na", "chal dal paisi", "have food", "not need food", "খাবার বিতরণ", "khabar bitoron", "donate food")),
    ("W", ("খাওয়ার পানি আছে", "khawar pani ache", "enough water")),
    ("MI", ("ওষুধ পেয়েছি", "oshudh paisi", "already got medicine", "অসুস্থ না", "osustho na", "nobody is sick")),
    ("BTD", ("নৌকা আছে", "নৌকা লাগবে না", "আটকা নাই", "nouka ache", "nouka lagbe na", "atka nai", "no boat needed", "have a boat")),
    ("BTDS", ("নিরাপদে", "ভালো আছি", "উদ্ধার হয়েছি", "nirapode", "valo achi", "uddhar hoisi", "we are safe", "everyone is fine", "rescued yesterday")),
    ("LTDB", ("নেমে গেছে", "কমে গেছে", "বন্যা হয় নাই", "neme gese", "kome gese", "bonna hoy nai", "gone down", "no flood")),
]


@dataclass
class Message:
    """A message in pieces, so that typing mistakes never lose track of a label."""

    pieces: List[Tuple[str, str]]  # (text, "", "PLACE", "HOUSEHOLDS", "PEOPLE" or "?")
    clues: set = field(default_factory=set)

    @property
    def text(self) -> str:
        return "".join(t for t, _ in self.pieces)

    def spans(self) -> List[Tuple[int, int, str]]:
        out, at = [], 0
        for text, kind in self.pieces:
            if kind and text:
                out.append((at, at + len(text), kind))
            at += len(text)
        return out


def clean(text: str) -> str:
    """The form the model reads. Inference must use the same one."""
    return unicodedata.normalize("NFC", text).lower()


def has_bangla(text: str) -> bool:
    return any("\u0980" <= ch <= "\u09ff" for ch in text)


# ---- Typing mistakes ----------------------------------------------------

_KEYS = {
    "a": "sqz", "b": "vn", "c": "xv", "d": "sf", "e": "wr", "f": "dg", "g": "fh", "h": "gj", "i": "uo", "j": "hk", "k": "jl",
    "l": "k", "m": "n", "n": "bm", "o": "ip", "p": "o", "q": "w", "r": "et", "s": "ad", "t": "ry", "u": "yi", "v": "cb", "w": "qe",
    "x": "zc", "y": "tu", "z": "x",
}
_LATIN_SWAPS = [
    ("chh", "ch"), ("ch", "c"), ("c", "ch"), ("sh", "s"), ("s", "sh"), ("bh", "v"), ("v", "bh"), ("b", "v"), ("z", "j"), ("j", "z"),
    ("ph", "f"), ("f", "ph"), ("kh", "k"), ("gh", "g"), ("dh", "d"), ("th", "t"), ("ee", "i"), ("i", "ee"), ("oo", "u"), ("u", "oo"),
    ("o", "a"), ("a", "o"), ("aa", "a"), ("a", "aa"), ("y", "i"), ("iya", "ia"), ("ganj", "gonj"), ("gonj", "ganj"), ("ou", "o"), ("e", "i"),
]
_BANGLA_SWAPS = [
    ("ী", "ি"), ("ি", "ী"), ("ূ", "ু"), ("ু", "ূ"), ("শ", "স"), ("স", "শ"), ("ষ", "শ"), ("ণ", "ন"), ("ন", "ণ"), ("ো", ""), ("ঁ", ""),
    ("ঞ্জ", "ন্জ"), ("জ", "য"), ("ছ", "চ"), ("ভ", "ব"), ("ঔ", "ও"), ("ও", "ঔ"), ("্য", ""), ("ই", "য়"),
]


def misspell(word: str, rng: random.Random) -> str:
    bangla = has_bangla(word)
    if len(word) < 4:
        return word
    if rng.random() < (0.8 if bangla else 0.65):
        swaps = [s for s in (_BANGLA_SWAPS if bangla else _LATIN_SWAPS) if s[0] in word]
        if swaps:
            old, new = rng.choice(swaps)
            at = rng.choice([m.start() for m in re.finditer(re.escape(old), word)])
            return word[:at] + new + word[at + len(old):]
    at = rng.randrange(1, len(word) - 1)
    kind = rng.randrange(4)
    if kind == 0:
        return word[:at] + word[at + 1:]
    if kind == 1:
        return word[:at] + word[at] + word[at:]
    if kind == 2 or bangla:
        return word[:at] + word[at + 1] + word[at] + word[at + 2:]
    return word[:at] + rng.choice(_KEYS.get(word[at], word[at])) + word[at + 1:]


def add_mistakes(message: Message, rng: random.Random, rate: float) -> Message:
    out = []
    for text, kind in message.pieces:
        if kind in ("HOUSEHOLDS", "PEOPLE", "?"):
            out.append((text, kind))
            continue
        parts = re.split(r"(\s+)", text)
        parts = [misspell(p, rng) if p.strip() and not re.search(r"[\d০-৯]", p) and rng.random() < rate else p for p in parts]
        text = "".join(parts)
        if not kind and rng.random() < rate:
            text = re.sub(r"[,.।!]", "", text)
        out.append((text, kind))
    return Message(out, message.clues)


# ---- Names and numbers --------------------------------------------------

class Names:
    """Place names to put in messages: the project's own places often, the rest of the country otherwise."""

    def __init__(self) -> None:
        from scripts.nlp.gazetteer import get_gazetteer

        data = json.loads(PLACES_FILE.read_text(encoding="utf-8"))
        own = [r for r in get_gazetteer() if r.level != "landmark"]
        self.own = {b: [a.lower() for r in own if r.level in ("upazila", "union") for a in r.aliases if has_bangla(a) == b] for b in (True, False)}
        self.areas = {True: [r[1] for r in data["upazilas"]], False: [r[0].lower() for r in data["upazilas"]]}
        self.unions = {True: [r[1] for r in data["unions"]], False: [r[0].lower() for r in data["unions"]]}
        self.districts = {True: [r[1] for r in data["districts"]], False: [r[0].lower() for r in data["districts"]]}

    def pick(self, bangla: bool, rng: random.Random) -> str:
        pool = rng.choices([self.own, self.areas, self.unions, self.districts], [0.35, 0.3, 0.2, 0.15])[0]
        name = re.sub(r"\s*\(.*?\)", "", rng.choice(pool[bangla])).strip()
        return misspell(name, rng) if rng.random() < 0.35 else name


def pick_number(kind: str, bangla: bool, rng: random.Random) -> str:
    """A count as typed: usually digits, sometimes a word."""
    if rng.random() < 0.13:
        words = [w for forms in NUMBER_WORDS.values() for w in forms if has_bangla(w) == bangla]
        return rng.choice(words)
    n = rng.choice([rng.randint(2, 12), rng.randint(5, 60), rng.randint(20, 400), rng.randint(1, 30) * 10, rng.randint(1, 30) * 100])
    if kind == "X":
        n = rng.randint(2, 9)
    text = str(n)
    if bangla and rng.random() < 0.85:
        text = text.translate(_BANGLA_DIGITS)
    return text


_SLOT = re.compile(r"(\{P2?\}|\{H\}|\{N\}|\{X\})")


def _fill(phrase: str, script: str, names: Names, rng: random.Random) -> List[Tuple[str, str]]:
    bangla = script == "bangla"
    out: List[Tuple[str, str]] = []
    for part in _SLOT.split(phrase):
        if part == "{P}":
            out.append((names.pick(bangla, rng), "PLACE"))
        elif part == "{P2}":
            out.append((rng.choice(names.districts[bangla]), "PLACE"))
        elif part == "{H}":
            out.append((pick_number("H", bangla, rng), "HOUSEHOLDS"))
        elif part == "{N}":
            out.append((pick_number("N", bangla, rng), "PEOPLE"))
        elif part == "{X}":
            old = re.search("বয়স|boyos|years old", phrase)
            n = str(rng.randint(55, 95) if old else rng.randint(2, 9))
            out.append((n.translate(_BANGLA_DIGITS) if bangla else n, ""))
        elif part:
            out.append((part, ""))
    return out


# ---- Assembled messages -------------------------------------------------

def _ruled_out(phrase: str) -> str:
    return "".join(flags for flags, cues in _RULES_OUT if any(clean(c) in clean(phrase) for c in cues))


def assemble(names: Names, rng: random.Random) -> Message:
    script = rng.choices(["bangla", "banglish", "english"], [0.36, 0.48, 0.16])[0]
    mixed = rng.random() < 0.12
    calm = rng.random() < 0.18
    parts: List[List[Tuple[str, str]]] = []
    flags, banned = set(), set()
    counted = False
    for _ in range(rng.choices([1, 2, 3, 4, 5], [0.24, 0.32, 0.24, 0.13, 0.07])[0]):
        s = rng.choice(["bangla", "banglish", "english"]) if mixed else script
        bank = BANKS[s]
        group = "" if calm or rng.random() < 0.3 else rng.choice([g for g in bank if g])
        phrase = rng.choice(bank[group])
        rules_out = set(_ruled_out(phrase)) if not group else set()
        if set(group) & banned or rules_out & flags:
            continue
        if counted and ("{H}" in phrase or "{N}" in phrase):
            continue
        counted = counted or "{H}" in phrase or "{N}" in phrase
        flags |= set(group)
        banned |= rules_out
        parts.append(_fill(phrase, s, names, rng))
    if rng.random() < 0.72:
        parts.insert(rng.choice([0, 0, len(parts), rng.randint(0, len(parts))]), _fill(rng.choice(PLACES[script]), script, names, rng))
    elif rng.random() < 0.4:
        parts.insert(0, [(rng.choice(UNNAMED[script]), "")])
    if not counted and rng.random() < 0.45:
        parts.insert(rng.randint(0, len(parts)), _fill(rng.choice(COUNTS[script]), script, names, rng))
    if rng.random() < 0.06:
        parts.append([("01" + "".join(rng.choice("0123456789") for _ in range(9)), "")])
    if not parts:
        parts = [[(rng.choice(UNNAMED[script]), "")]]
    joiner = rng.choice([" ", ", ", ". ", "। " if script == "bangla" else ". ", None])
    pieces: List[Tuple[str, str]] = []
    for i, part in enumerate(parts):
        if i:
            pieces.append((joiner or rng.choice([" ", ", ", ". ", " - ", "! ", " ar "]), ""))
        pieces.extend(part)
    return Message(pieces, {_FLAG[f] for f in flags})


# ---- Written messages ---------------------------------------------------

_NUMBER_WORD_LIST = sorted({clean(w) for forms in NUMBER_WORDS.values() for w in forms}, key=len, reverse=True)


def _number_in(typed: str) -> Optional[Tuple[int, int]]:
    typed = clean(typed)
    digits = re.search(r"[\d০-৯]+", typed)
    if digits:
        return digits.span()
    for word in _NUMBER_WORD_LIST:
        at = typed.find(word)
        if at >= 0:
            return at, at + len(word)
    return None


def read_message(row: Dict) -> Message:
    """A stored message, cut into pieces at its labels."""
    text = clean(row["text"])
    marks = []
    if row.get("place"):
        at = text.find(clean(row["place"]))
        if at >= 0:
            marks.append((at, at + len(clean(row["place"])), "PLACE"))
    for kind in ("households", "people"):
        typed = row.get(f"{kind}_text")
        at = text.find(clean(typed)) if typed else -1
        if at < 0:
            continue
        number = _number_in(typed)
        # A count worded in a way not listed is left out of training, not marked wrong.
        start, end, tag = (at + number[0], at + number[1], kind.upper()) if number else (at, at + len(clean(typed)), "?")
        marks.append((start, end, tag))
    pieces, done = [], 0
    for start, end, kind in sorted(marks):
        if start < done:
            continue
        pieces += [(text[done:start], ""), (text[start:end], kind)]
        done = end
    pieces.append((text[done:], ""))
    clues = set(row["needs"]) | {c for c in CLUES[5:] if row.get(c)}
    if "trapped" in clues:
        clues.add("Boat Rescue")
    return Message([p for p in pieces if p[0]], clues)


def vary(message: Message, names: Names, rng: random.Random) -> Message:
    """The same message about another place, with another count."""
    pieces = []
    for text, kind in message.pieces:
        if kind == "PLACE" and rng.random() < 0.6:
            text = names.pick(has_bangla(text), rng)
        elif kind in ("HOUSEHOLDS", "PEOPLE") and rng.random() < 0.5:
            text = pick_number(kind, has_bangla(text), rng)
        pieces.append((text, kind))
    return Message(pieces, message.clues)


def load_messages(name: str) -> List[Dict]:
    with open(MESSAGES_DIR / f"{name}.jsonl", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def epoch_messages(written: List[Message], names: Names, rng: random.Random, assembled: int, copies: int) -> List[Message]:
    out = [add_mistakes(assemble(names, rng), rng, rng.choice([0, 0, 0.1, 0.3])) for _ in range(assembled)]
    for _ in range(copies):
        out += [add_mistakes(vary(m, names, rng), rng, rng.choice([0, 0, 0.08, 0.2])) for m in written]
    rng.shuffle(out)
    return out


def encode(message: Message, tokenizer, max_length: int) -> Dict:
    text = clean(message.text)
    enc = tokenizer(text, truncation=True, max_length=max_length, return_offsets_mapping=True)
    spans = message.spans()
    tags = []
    last = None
    for start, end in enc["offset_mapping"]:
        if end <= start:
            tags.append(IGNORE)
            continue
        hit = next((s for s in spans if start < s[1] and end > s[0]), None)
        if hit is None:
            tags.append(0)
        elif hit[2] == "?":
            tags.append(IGNORE)
        else:
            tags.append(TAGS.index(("I-" if hit == last else "B-") + hit[2]))
        last = hit
    return {"input_ids": enc["input_ids"], "tags": tags, "clues": [float(c in message.clues) for c in CLUES]}


if __name__ == "__main__":
    rng = random.Random(1)
    names = Names()
    for _ in range(30):
        m = add_mistakes(assemble(names, rng), rng, rng.choice([0, 0, 0.1, 0.3]))
        print(m.text, "|", sorted(m.clues), [m.text[a:b] + "=" + k for a, b, k in m.spans()])
