"""
ReliefNet NLP — Dataset Generator.

Synthesises a labelled corpus of Bangla / Banglish / English disaster
distress SMS for training the ReliefNet SMS NLU model.

Generation strategy
-------------------
1.  Pick a target location from the canonical gazetteer (built from the
    project's own boundary + institution files), or deliberately pick *no*
    location so the model learns to say "unknown" instead of hallucinating.
2.  Pick 1-4 need categories and render each as a surface form drawn from
    the taxonomy, in a randomly chosen script (Bangla / Banglish / English).
3.  Render the quantity expression ("50 poribar", "৫০ পরিবার", "15 families").
4.  Render a severity cue that is *consistent* with the needs and with the
    trapped state.
5.  Compose the sentence from openers, location phrases, need clauses,
    quantity clauses, severity clauses and fillers.
6.  Apply controlled corruption (typos, code-switching, transliteration
    drift, spacing, punctuation noise) and record every phenomenon applied
    in the example's "phenomena" field so a robustness slice can be built.

Guarantees
----------
*   Labels are never derived from the rendered surface text — they come from
    the generation plan.  So the corpus is label-correct by construction and
    does not encode the regex parser's bugs.
*   Every example records which phenomena were applied, enabling a held-out
    "hard" slice composed only of heavily corrupted examples.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.nlp import taxonomy as TX  # noqa: E402
from scripts.nlp.gazetteer import LocationRecord, get_gazetteer  # noqa: E402
from scripts.nlp.label_space import HOUSEHOLD_VALUES  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = REPO_ROOT / "data" / "nlp"

# ---------------------------------------------------------------------------
# Bangla <-> ASCII digit handling
# ---------------------------------------------------------------------------
BANGLA_DIGIT_MAP = {
    "০": "0", "১": "1", "২": "2", "৩": "3", "৪": "4",
    "৫": "5", "৬": "6", "৭": "7", "৮": "8", "৯": "9",
}


def to_bangla_digits(text: str) -> str:
    return "".join(BANGLA_DIGIT_MAP.get(ch, ch) for ch in text)


def to_ascii_digits(text: str) -> str:
    return "".join(
        str(ord(ch) - ord("০")) if "০" <= ch <= "৯" else ch for ch in text
    )


# ---------------------------------------------------------------------------
# Script detection helpers
# ---------------------------------------------------------------------------
def has_bangla(text: str) -> bool:
    return any("ঀ" <= ch <= "৿" for ch in text)


def is_banglish(text: str) -> bool:
    """Latin script that is not plain English (has Bangla-latinised morphology)."""
    if has_bangla(text):
        return False
    markers = (
        "lagbe", "lagbche", "dorkar", "chai", "hobe", "ne ", "nei",
        "apar", "elaka", "ghar", "bari", "poribar", "jon", "dini", "din",
        "jaldi", "dhrut", "sahayya", "ashroy", "khabar", "oshud", "pani",
        "bo", "bhai", "oi", "yes", "no", "as ", "ache", "ese", "useche",
    )
    low = text.lower()
    return any(m in low for m in markers)


# ---------------------------------------------------------------------------
# Typo / corruption operators
# ---------------------------------------------------------------------------
def typo_drop_char(text: str, rng: random.Random) -> Tuple[str, bool]:
    if len(text) < 6:
        return text, False
    idx = rng.randrange(1, len(text) - 1)
    if text[idx] == " ":
        return text, False
    return text[:idx] + text[idx + 1:], True


def typo_swap_adjacent(text: str, rng: random.Random) -> Tuple[str, bool]:
    if len(text) < 6:
        return text, False
    idx = rng.randrange(1, len(text) - 2)
    if text[idx] == " " or text[idx + 1] == " ":
        return text, False
    return text[:idx] + text[idx + 1] + text[idx] + text[idx + 2:], True


def typo_duplicate_char(text: str, rng: random.Random) -> Tuple[str, bool]:
    if len(text) < 6:
        return text, False
    idx = rng.randrange(1, len(text) - 1)
    if text[idx] == " ":
        return text, False
    return text[:idx] + text[idx] + text[idx:], True


def typo_benglish_confusion(text: str, rng: random.Random) -> Tuple[str, bool]:
    pairs = TX._BANGLISH_CONFUSION
    candidates = [(a, b) for a, b in pairs if a in text.lower()]
    if not candidates:
        return text, False
    src, dst = rng.choice(candidates)
    idx = text.lower().find(src)
    if idx < 0:
        return text, False
    if src == dst:
        return text, False
    # Replace only the first occurrence, preserving the tail's case style.
    original = text[idx: idx + len(src)]
    if original.isupper():
        repl = dst.upper()
    elif original.istitle():
        repl = dst.title()
    else:
        repl = dst
    return text[:idx] + repl + text[idx + len(src):], True


def typo_qwerty_neighbour(text: str, rng: random.Random) -> Tuple[str, bool]:
    idxs = [
        i for i, ch in enumerate(text)
        if ch.isalpha() and ch.lower() in TX._QWERTY_NEIGHBOURS
    ]
    if not idxs:
        return text, False
    idx = rng.choice(idxs)
    ch = text[idx]
    neighbours = TX._QWERTY_NEIGHBOURS[ch.lower()]
    repl = rng.choice(neighbours)
    if ch.isupper():
        repl = repl.upper()
    return text[:idx] + repl + text[idx + 1:], True


TYPO_OPS = {
    "typo:drop": typo_drop_char,
    "typo:swap": typo_swap_adjacent,
    "typo:duplicate": typo_duplicate_char,
    "typo:benglish": typo_benglish_confusion,
    "typo:qwerty": typo_qwerty_neighbour,
}


def corrupt(
    text: str,
    rng: random.Random,
    phenomena: List[str],
    intensity: float,
    protect: Optional[set] = None,
) -> str:
    """
    Apply random corruptions, tagging each applied phenomenon.

    `protect` holds the lower-cased surface forms that carry a label
    (location names, need keywords).  Those tokens may receive at most a
    *mild* corruption — one that keeps them recognisable — because a token
    that is destroyed entirely (e.g. "ashroy" -> "ashrky") produces an
    unlearnable example: the label says Shelter but nothing in the message
    supports it, which teaches the model to guess.
    """
    if intensity <= 0:
        return text

    protect = protect or set()

    # Typos are applied to the location surface form and to Latin-script
    # segments only — corrupting Bangla script produces gibberish that does
    # not reflect real-world typing behaviour.
    segments = text.split(" ")
    out: List[str] = []
    for seg in segments:
        if has_bangla(seg) or len(seg) < 5:
            out.append(seg)
            continue

        # A segment is protected when it matches a protected token, or when
        # it is part of one.  Multi-word protected forms (e.g. "shukno
        # khabar") are protected word by word.
        is_protected = seg.lower().strip(".,!") in protect

        if is_protected:
            # Only the mildest corruptions are allowed on protected tokens.
            mild = ("typo:duplicate", "typo:benglish")
            if rng.random() < intensity * 0.5:
                op_name = rng.choice(mild)
                seg, changed = TYPO_OPS[op_name](seg, rng)
                if changed:
                    phenomena.append(op_name)
            out.append(seg)
            continue

        if rng.random() < intensity:
            op_name = rng.choice(list(TYPO_OPS))
            seg, changed = TYPO_OPS[op_name](seg, rng)
            if changed:
                phenomena.append(op_name)
        out.append(seg)
    return " ".join(out)


# ---------------------------------------------------------------------------
# Surface-form rendering
# ---------------------------------------------------------------------------
def render_number(value: int, rng: random.Random, allow_bangla: bool = True) -> str:
    """Render an integer in a random numeral script."""
    if allow_bangla and rng.random() < 0.35:
        return to_bangla_digits(str(value))
    return str(value)


def pick_script_forms(forms: List[Tuple[str, str]], rng: random.Random) -> Tuple[str, str]:
    """Pick one surface form, preferring a script-consistent one later."""
    form, prov = rng.choice(forms)
    return form, prov


def pick_matching_script(
    forms: List[Tuple[str, str]], rng: random.Random, want_bangla: Optional[bool]
) -> Tuple[str, str]:
    if want_bangla is None:
        return pick_script_forms(forms, rng)
    matching = []
    for form, prov in forms:
        is_bn = has_bangla(form)
        if is_bn == want_bangla:
            matching.append((form, prov))
    if matching:
        return rng.choice(matching)
    return pick_script_forms(forms, rng)


# ---------------------------------------------------------------------------
# Location phrase rendering
# ---------------------------------------------------------------------------
def render_location_phrase(
    record: LocationRecord,
    rng: random.Random,
    phenomena: List[str],
    allow_typo: bool,
) -> Tuple[str, str, str]:
    """
    Render a natural mention of the location.

    Returns (phrase, surface_form, provenance).
    """
    aliases = list(record.aliases)
    if not aliases:
        return "", "", "none"

    # Prefer short, conversational aliases.
    short = [a for a in aliases if len(a) <= 22]
    pool = short or aliases

    # Group by script to keep the phrase internally consistent.
    bn_pool = [a for a in pool if has_bangla(a)]
    latin_pool = [a for a in pool if not has_bangla(a)]

    want_bangla: Optional[bool]
    roll = rng.random()
    if roll < 0.35 and bn_pool:
        want_bangla = True
    elif roll < 0.75 and latin_pool:
        want_bangla = False
    else:
        want_bangla = None

    surface, prov = pick_matching_script(
        [(a, "gazetteer") for a in pool], rng, want_bangla
    )

    if allow_typo and not has_bangla(surface) and rng.random() < 0.30:
        # The location surface carries the label, so it may only receive
        # mild corruptions that keep it recognisable.
        surface = corrupt(surface, rng, phenomena, 0.5, protect={surface.lower()})
        if any(p.startswith("typo:") for p in phenomena):
            prov = "gazetteer:corrupted"

    # Wrap in a natural frame.
    frames_bangla = ["{a}", "{a}তে", "{a} এলাকায়", "{a} উপজেলায়", "{a} থেকে"]
    frames_latin = ["{a}", "{a} te", "{a} er", "{a} area te", "in {a}", "at {a}", "from {a}"]
    if has_bangla(surface):
        frame = rng.choice(frames_bangla)
    else:
        frame = rng.choice(frames_latin)
    phrase = frame.format(a=surface)
    return phrase, surface, prov


def render_deictic_phrase(rng: random.Random, phenomena: List[str]) -> Tuple[str, str]:
    form, prov = rng.choice(TX.DEICTIC_REFERENCES)
    return form, prov


# ---------------------------------------------------------------------------
# Need phrase rendering
# ---------------------------------------------------------------------------
def render_need_phrase(
    need: str, rng: random.Random, phenomena: List[str], allow_typo: bool
) -> Tuple[str, str, str]:
    forms = TX.NEED_SURFACE_FORMS[need]
    bn = [f for f in forms if has_bangla(f[0])]
    latin = [f for f in forms if not has_bangla(f[0])]

    roll = rng.random()
    if roll < 0.4 and bn:
        surface, prov = rng.choice(bn)
    elif roll < 0.85 and latin:
        surface, prov = rng.choice(latin)
    else:
        surface, prov = rng.choice(forms)

    if allow_typo and not has_bangla(surface) and rng.random() < 0.25:
        # The need surface carries the label, so it may only receive mild
        # corruptions that keep the keyword recognisable.
        surface = corrupt(surface, rng, phenomena, 0.5, protect={surface.lower()})
        if any(p.startswith("typo:") for p in phenomena):
            prov = "taxonomy:corrupted"

    return surface, prov, need


# ---------------------------------------------------------------------------
# Quantity phrase rendering
# ---------------------------------------------------------------------------
def render_quantity_phrase(
    households: Optional[int],
    people: Optional[int],
    rng: random.Random,
    phenomena: List[str],
) -> Tuple[str, str, str]:
    """
    Render '50 poribar' / '৫০ পরিবার' / '15 families' style clause.

    Returns (phrase, marker, kind) where kind is "households", "people" or
    "none".  The caller uses `kind` to decide which label the rendered
    quantity corresponds to, so the text and the annotation can never
    disagree about what was actually stated.
    """
    if households is None and people is None:
        return "", "", "none"

    use_people = people is not None and (
        households is None or rng.random() < 0.3
    )
    value = people if use_people else households
    marker_forms = TX.PEOPLE_MARKERS if use_people else TX.HOUSEHOLD_MARKERS

    bn = [f for f in marker_forms if has_bangla(f[0])]
    latin = [f for f in marker_forms if not has_bangla(f[0])]
    if rng.random() < 0.45 and bn:
        marker, _ = rng.choice(bn)
    elif latin:
        marker, _ = rng.choice(latin)
    else:
        marker, _ = rng.choice(marker_forms)

    num = render_number(int(value), rng)
    phrase = f"{num} {marker}"
    if not has_bangla(phrase) and rng.random() < 0.25:
        # The marker carries the label, so it is protected from corruption
        # that would break the number<->marker adjacency the model must learn.
        phrase = corrupt(phrase, rng, phenomena, 0.5, protect={marker.lower()})
    return phrase, marker, ("people" if use_people else "households")


def render_depth_phrase(rng: random.Random) -> str:
    """Render a water-depth statement."""
    feet = rng.choice([2, 3, 4, 5, 6, 7, 8])
    bn = [f for f in TX.DEPTH_MARKERS if has_bangla(f[0])]
    latin = [f for f in TX.DEPTH_MARKERS if not has_bangla(f[0])]
    marker, _ = rng.choice(bn or latin)   # unpack (surface_form, provenance)
    num = render_number(feet, rng)
    return f"{num} {marker}"


# ---------------------------------------------------------------------------
# Severity rendering
# ---------------------------------------------------------------------------
def render_severity_phrase(
    severity: str, rng: random.Random, phenomena: List[str], trapped: bool
) -> Tuple[str, str]:
    """
    Render a cue that genuinely supports the severity label.

    A CRITICAL label must be backed by a critical-class cue, so the pool is
    restricted to the class matching the label.  This guarantees every
    labelled example is textually self-consistent, which is what lets the
    model learn severity from evidence rather than from a prior.
    """
    if severity == "CRITICAL":
        pool = TX.CRITICAL_CUES
    elif severity == "SEVERE":
        pool = TX.SEVERE_CUES
    else:
        # MODERATE messages carry no escalation cue; a plain need request
        # with no distress marker is the correct surface realisation.
        pool = []

    if not pool:
        return "", "taxonomy:severity"

    bn = [f for f in pool if has_bangla(f[0])]
    latin = [f for f in pool if not has_bangla(f[0])]
    if rng.random() < 0.45 and bn:
        form, _ = rng.choice(bn)
    elif latin:
        form, _ = rng.choice(latin)
    else:
        form, _ = rng.choice(pool)
    return form, "taxonomy:severity"


# ---------------------------------------------------------------------------
# Severity-matched vocabulary selection
# ---------------------------------------------------------------------------
# Words that would imply a severity the label does not carry.  A message
# labelled MODERATE must not contain one of these, or the annotation
# contradicts the text.
_CRITICAL_ONLY_WORDS = [
    "জরুরী", "জরুরি", "জরুরি", "urgent", "urgennt", "emergency", "emergeny",
    "emeregency", "trapped", "rescue", "panic", "উদ্ধার", "বাঁচান", "sahayya",
    "help", "help!", "critical", "danger", "জান বাঁচান", "sos", "SOS",
    "panibondi", "পানিবন্দী", "jaldi", "jodroi", "atke", "buj boshe",
    "majhe majhe", "immediat", "no delay", "দেরি না", "জরুরি প্রয়োজন",
]

_SEVERE_ONLY_WORDS = [
    "bonnya", "বন্যা", "pani boroche", "pani bareche", "pani useche",
    "pani uthese", "khabar sesh", "situation", "problem", "dorkar",
]


def contains_any(text: str, words: List[str]) -> bool:
    n = text.lower()
    return any(w.lower() in n for w in words)


def pick_severity_matched(
    options: List[str], severity: str, rng: random.Random
) -> str:
    """
    Choose a phrase whose own severity does not exceed the message's label.

    MODERATE messages draw only from phrases free of escalation wording;
    SEVERE messages additionally avoid life-safety wording; CRITICAL
    messages may use anything.
    """
    if severity == "MODERATE":
        safe = [o for o in options if not contains_any(o, _CRITICAL_ONLY_WORDS)
                and not contains_any(o, _SEVERE_ONLY_WORDS)]
        if safe:
            return rng.choice(safe)
    elif severity == "SEVERE":
        safe = [o for o in options if not contains_any(o, _CRITICAL_ONLY_WORDS)]
        if safe:
            return rng.choice(safe)
    return rng.choice(options)


# ---------------------------------------------------------------------------
# Sentence composition
# ---------------------------------------------------------------------------
def compose_sentence(
    record: Optional[LocationRecord],
    needs: List[str],
    severity: str,
    households: Optional[int],
    people: Optional[int],
    trapped: bool,
    rng: random.Random,
    phenomena: List[str],
    allow_typo: bool,
    force_deictic: bool,
    use_landmark: bool,
    landmark: Optional[LocationRecord],
) -> Tuple[str, Dict]:
    """Compose one SMS.  Returns (text, annotation_details)."""
    parts: List[str] = []
    detail: Dict = {
        "need_surface_forms": {},
        "household_surface": "",
        "people_surface": "",
        "location_surface_form": "",
    }
    # Tokens that carry a label.  They must survive the whole-message
    # corruption pass with enough structure left to be recognisable,
    # otherwise the example becomes contradictory.
    protected: set = set()

    # --- opener ---
    # Openers are chosen to match the severity class.  A MODERATE message
    # must not open with "জরুরী সাহায্য দরকার!", because the label would then
    # contradict the text and the model would learn that severity is noise.
    if rng.random() < 0.55:
        parts.append(pick_severity_matched(TX.OPENERS, severity, rng))

    # --- location ---
    if force_deictic:
        phrase, prov = render_deictic_phrase(rng, phenomena)
        parts.append(phrase)
        detail["location_surface_form"] = phrase
        detail["location_provenance"] = prov
    elif use_landmark and landmark is not None:
        frame, _ = rng.choice(TX.LANDMARK_FRAMES)
        parts.append(frame)
        detail["location_surface_form"] = frame
        detail["location_provenance"] = "taxonomy:landmark_frame"
    elif record is not None:
        phrase, surface, prov = render_location_phrase(
            record, rng, phenomena, allow_typo
        )
        parts.append(phrase)
        detail["location_surface_form"] = surface
        detail["location_provenance"] = prov
        protected.add(surface.lower())
        # Protect each word of a multi-word location form individually.
        protected.update(w.strip(".,!").lower() for w in surface.split())
    else:
        phrase, prov = render_deictic_phrase(rng, phenomena)
        parts.append(phrase)
        detail["location_surface_form"] = phrase
        detail["location_provenance"] = prov

    # --- need clauses ---
    for need in needs:
        surface, prov, _ = render_need_phrase(need, rng, phenomena, allow_typo)
        detail["need_surface_forms"][need] = surface
        protected.add(surface.lower())
        protected.update(w.strip(".,!").lower() for w in surface.split())
        connector = rng.choice([", ", " ", " - ", ". "])
        parts.append(connector + surface)
        # Frequently add the "lagbe / dorkar / chai" request suffix.
        if rng.random() < 0.55:
            suffix_forms = [
                "lagbe", "dorkar", "chai", "lagbche", "dorkar ache",
                "প্রয়োজন", "লাগবে", "দরকার", "চাই",
            ]
            if not has_bangla(surface):
                suffix = rng.choice(
                    [s for s in suffix_forms if not has_bangla(s)]
                    + [s for s in suffix_forms if has_bangla(s)]
                )
            else:
                suffix = rng.choice(
                    [s for s in suffix_forms if has_bangla(s)]
                    + [s for s in suffix_forms if not has_bangla(s)]
                )
            parts.append(" " + suffix)

    # --- explicit trapped-state clause ---
    # The `is_trapped` label must be textually grounded, so when it is set
    # a dedicated trapped cue is always rendered.  Without this, a message
    # could carry is_trapped=True with no "panibondi"/"atke achi" evidence
    # and the model would learn to guess the flag from unrelated cues.
    if trapped:
        trapped_cues = [
            "panibondi", "পানিবন্দী", "atke achi", "buj boshe achi",
            "আটকে আছি", "বুজ বসে আছি", "trapped", "atke", "atke ache",
        ]
        cue = rng.choice(trapped_cues)
        parts.append(", " + cue)
        # Protect the cue and each of its words: the whole-message
        # corruption pass splits on spaces, so a multi-word cue would
        # otherwise lose its evidence.
        protected.add(cue.lower())
        protected.update(w.strip(".,!").lower() for w in cue.split())

    # --- quantity ---
    qty_phrase, marker, qty_kind = render_quantity_phrase(
        households, people, rng, phenomena
    )
    if qty_phrase:
        parts.append(", " + qty_phrase)
        if qty_kind == "people":
            detail["people_surface"] = qty_phrase
        else:
            detail["household_surface"] = qty_phrase
        protected.add(marker.lower())

    # The rendered quantity determines which label it evidences.  When the
    # message states a people count, that is what the text supports; the
    # household count is then derived, never asserted independently.
    if qty_kind == "people":
        stated_households = None
        stated_people = people
    elif qty_kind == "households":
        stated_households = households
        stated_people = None
    else:
        stated_households = None
        stated_people = None
    detail["stated_households"] = stated_households
    detail["stated_people"] = stated_people

    # --- depth ---
    if severity in ("SEVERE", "CRITICAL") and rng.random() < 0.35:
        parts.append(", pani " + render_depth_phrase(rng))

    # --- severity cue ---
    # The cue is mandatory whenever the severity label is not the default
    # MODERATE, and whenever the number of needs alone would not justify
    # the label.  Without this, a single-need SEVERE message carries no
    # textual evidence of being SEVERE and the annotation contradicts the
    # message.
    needs_imply_severity = len(needs) >= 2
    cue_required = (
        severity == "CRITICAL"
        or trapped
        or (severity == "SEVERE" and not needs_imply_severity)
        or rng.random() < 0.45
    )
    if cue_required:
        sev_phrase, _ = render_severity_phrase(severity, rng, phenomena, trapped)
        if sev_phrase:
            parts.append(", " + sev_phrase)

    # --- filler ---
    if rng.random() < 0.45:
        parts.append(", " + pick_severity_matched(TX.FILLERS, severity, rng))

    text = " ".join(p for p in parts if p).strip()
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.!?])", r"\1", text)

    detail["protected_tokens"] = sorted(protected)
    return text, detail


# ---------------------------------------------------------------------------
# Label resolution
# ---------------------------------------------------------------------------
def resolve_location_record(
    records: List[LocationRecord], rng: random.Random
) -> Tuple[Optional[LocationRecord], Optional[LocationRecord], bool]:
    """
    Choose a target location.

    Returns (target_record, landmark_record, use_landmark).

    Locations are drawn preferentially from upazila/union level because
    those are what citizens actually name; district and division level are
    included at lower probability.
    """
    by_level: Dict[str, List[LocationRecord]] = {}
    for r in records:
        by_level.setdefault(r.level, []).append(r)

    landmarks = by_level.get("landmark", [])
    use_landmark = bool(landmarks) and rng.random() < 0.22

    if use_landmark:
        lm = rng.choice(landmarks)
        # The true location is the administrative area containing the landmark.
        target = _administrative_container_for(records, lm)
        return target, lm, True

    roll = rng.random()
    if roll < 0.50:
        pool = by_level.get("upazila", [])
    elif roll < 0.80:
        pool = by_level.get("union", [])
    elif roll < 0.94:
        pool = by_level.get("district", [])
    else:
        pool = by_level.get("division", [])
    if not pool:
        pool = by_level.get("upazila", []) or by_level.get("district", [])
    return rng.choice(pool), None, False


def _administrative_container_for(
    records: List[LocationRecord], landmark: LocationRecord
) -> Optional[LocationRecord]:
    """Find the admin area that contains a given landmark."""
    if landmark.union:
        for r in records:
            if r.level == "union" and r.canonical.lower() == landmark.union.lower():
                return r
    if landmark.upazila:
        for r in records:
            if r.level == "upazila" and r.canonical.lower() == landmark.upazila.lower():
                return r
    if landmark.district:
        for r in records:
            if r.level == "district" and r.canonical.lower() == landmark.district.lower():
                return r
    return None


def pick_needs(rng: random.Random) -> List[str]:
    """
    Choose the need categories present in one SMS.

    Real distress SMS overwhelmingly mention one or two needs; four needs
    in a single 2G message is rare.  The distribution is skewed accordingly
    so the model does not learn to expect four simultaneous needs.
    """
    n = rng.choices([1, 2, 3, 4], weights=[0.46, 0.36, 0.14, 0.04])[0]
    return rng.sample(TX.NEED_CATEGORIES, n)


def decide_severity(
    needs: List[str], trapped: bool, rng: random.Random
) -> str:
    """
    Decide severity *from the plan*, never from the rendered text.

    This is what the current regex parser gets wrong: it can match the
    'Boat Rescue' need while scoring the message MODERATE because the
    severity keyword list looks for a different surface string.

    Rules
    -----
    CRITICAL  - the message asserts a life-safety emergency: the citizen is
                trapped, or requires rescue.  This is grounded in a rendered
                critical cue, never assigned at random, so a CRITICAL label
                always has textual support.
    SEVERE    - two or more simultaneous needs, i.e. the household is short
                of more than one essential.
    MODERATE  - a routine single-need supply request.

    The rule is deliberately a pure function of (needs, trapped) so that
    severity is always derivable from the message text.  A stochastic
    severity would produce labels the text cannot support, and the model
    would be trained on noise.
    """
    if trapped or "Boat Rescue" in needs:
        return "CRITICAL"
    if len(needs) >= 2:
        return "SEVERE"
    return "MODERATE"


def pick_quantity(rng: random.Random) -> Tuple[Optional[int], Optional[int]]:
    """
    Choose the stated quantity.

    The people-per-household ratio is fixed at 4, matching the heuristic the
    production parser applies ("1 household ~ 4 people").  A varying ratio
    would make the household/people relation inconsistent with the backend
    contract and would teach the model a ratio that does not hold at
    inference time.
    """
    if rng.random() < 0.24:
        return None, None
    # Drawn from the shared household vocabulary so the corpus and the
    # model's classification head cannot drift apart.
    households = rng.choice(HOUSEHOLD_VALUES)
    if rng.random() < 0.18:
        return households, households * 4
    return households, None


# ---------------------------------------------------------------------------
# Main generation loop
# ---------------------------------------------------------------------------
def generate(
    n_examples: int,
    seed: int,
    records: List[LocationRecord],
    hard_ratio: float = 0.25,
    no_location_ratio: float = 0.14,
) -> List[Dict]:
    rng = random.Random(seed)
    examples: List[Dict] = []

    for idx in range(n_examples):
        phenomena: List[str] = []

        is_hard = rng.random() < hard_ratio
        typo_intensity = 0.75 if is_hard else 0.22

        target, landmark, use_landmark = resolve_location_record(records, rng)
        force_no_location = rng.random() < no_location_ratio

        needs = pick_needs(rng)
        trapped = "Boat Rescue" in needs and rng.random() < 0.72
        severity = decide_severity(needs, trapped, rng)
        households, people = pick_quantity(rng)

        text, detail = compose_sentence(
            record=target,
            needs=needs,
            severity=severity,
            households=households,
            people=people,
            trapped=trapped,
            rng=rng,
            phenomena=phenomena,
            allow_typo=is_hard or rng.random() < 0.4,
            force_deictic=force_no_location,
            use_landmark=use_landmark,
            landmark=landmark,
        )

        # Whole-message corruption pass for the hard slice.  Label-bearing
        # tokens are protected so the example stays learnable.
        if is_hard:
            protected = set(detail.get("protected_tokens", []))
            text = corrupt(text, rng, phenomena, 0.45, protect=protected)

        # Script-level phenomena tagging.  The tag reflects the *dominant*
        # script of the message, not merely its presence: a single Bangla
        # word inside an otherwise Latin message is code-switching, not a
        # Bangla message.
        bangla_chars = sum(1 for ch in text if "ঀ" <= ch <= "৿")
        latin_chars = sum(1 for ch in text if ch.isascii() and ch.isalpha())
        if bangla_chars == 0:
            phenomena.append("script:banglish" if is_banglish(text) else "script:english")
        elif latin_chars == 0:
            phenomena.append("script:bangla")
        else:
            dominant = "bangla" if bangla_chars >= latin_chars else "latin"
            phenomena.append(f"script:dominant_{dominant}")
            phenomena.append("script:code_switched")

        if any("০" <= ch <= "৯" for ch in text):
            phenomena.append("script:bangla_numerals")

        if force_no_location:
            location_canonical = ""
            location_level = ""
            location_context = ""
            division = district = upazila = union = ""
            lat = lon = None
            confidence = "LOW"
            label_location = None
        else:
            assert target is not None
            location_canonical = target.canonical
            location_level = target.level
            location_context = target.context_label
            division = target.division or ""
            district = target.district or ""
            upazila = target.upazila or ""
            union = target.union or ""
            lat = target.lat
            lon = target.lon
            confidence = "HIGH" if not force_no_location else "LOW"
            label_location = target.canonical

        # Labels reflect what the message actually states.  A quantity
        # rendered as a people count is labelled as people; a quantity
        # rendered as a household count is labelled as households.  The
        # counterpart is derived, not asserted.
        stated_households = detail.get("stated_households")
        stated_people = detail.get("stated_people")

        if stated_people is not None:
            # Round rather than floor so the 4:1 ratio is preserved.
            label_households = max(1, round(stated_people / 4))
            label_people = stated_people
        elif stated_households is not None:
            label_households = stated_households
            label_people = stated_households * 4
        else:
            label_households = None
            label_people = None

        examples.append(
            {
                "id": f"reliefnet-sms-{idx:06d}",
                "text": text,
                "labels": {
                    "location_canonical": location_canonical,
                    "location_level": location_level,
                    "location_context": location_context,
                    "division": division or None,
                    "district": district or None,
                    "upazila": upazila or None,
                    "union": union or None,
                    "lat": lat,
                    "lon": lon,
                    "needs": needs,
                    "severity": severity,
                    "households": label_households,
                    "people": label_people,
                    "is_trapped": trapped,
                    "location_confidence": confidence,
                },
                "meta": {
                    "phenomena": sorted(set(phenomena)),
                    "is_hard": is_hard,
                    "location_surface_form": detail.get("location_surface_form", ""),
                    "location_provenance": detail.get("location_provenance", ""),
                    "need_surface_forms": detail.get("need_surface_forms", {}),
                    "household_surface": detail.get("household_surface", ""),
                    "people_surface": detail.get("people_surface", ""),
                    "protected_tokens": detail.get("protected_tokens", []),
                    "generator": "reliefnet.nlp.build_dataset/v1",
                    "seed": seed,
                },
            }
        )

    return examples


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=20260226)
    ap.add_argument("--out", type=str, default=str(OUTPUT_DIR))
    args = ap.parse_args()

    records = get_gazetteer()
    examples = generate(args.n, args.seed, records)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(out_dir / "banglish_sms_dataset.jsonl", "w", encoding="utf-8") as fh:
        for ex in examples:
            fh.write(json.dumps(ex, ensure_ascii=False) + "\n")

    print(f"generated {len(examples)} examples -> {out_dir / 'banglish_sms_dataset.jsonl'}")

    # Quick label distribution report.
    from collections import Counter

    sev = Counter(e["labels"]["severity"] for e in examples)
    print("severity:", dict(sev))
    need_counts = Counter()
    for e in examples:
        need_counts.update(e["labels"]["needs"])
    print("needs:", dict(need_counts))
    hard = sum(1 for e in examples if e["meta"]["is_hard"])
    print(f"hard slice: {hard} ({hard / len(examples):.1%})")
    nolocation = sum(1 for e in examples if not e["labels"]["location_canonical"])
    print(f"no-location examples: {nolocation} ({nolocation / len(examples):.1%})")


if __name__ == "__main__":
    main()
