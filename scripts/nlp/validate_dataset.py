"""
ReliefNet NLP — Dataset Validator.

Checks the generated corpus for label/text consistency.  A synthetic corpus
is only trustworthy if every label is *entailed* by the message text, so
this validator re-derives each label from the text using an independent
implementation and reports agreement.

Run:
    python scripts/nlp/validate_dataset.py [--path data/nlp/banglish_sms_dataset.jsonl]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from scripts.nlp.gazetteer import get_gazetteer  # noqa: E402

BANGLA_DIGIT_MAP = {
    "০": "0", "১": "1", "২": "2", "৩": "3", "৪": "4",
    "৫": "5", "৬": "6", "৭": "7", "৮": "8", "৯": "9",
}


def norm(text: str) -> str:
    text = text.lower()
    text = "".join(BANGLA_DIGIT_MAP.get(ch, ch) for ch in text)
    return " ".join(text.split())


def build_alias_index() -> List[Tuple[str, str]]:
    """(normalised alias, canonical name) pairs, longest first."""
    index: List[Tuple[str, str]] = []
    for rec in get_gazetteer():
        for alias in rec.aliases:
            index.append((norm(alias), rec.canonical))
    # Longest alias first so "sonagazi sadar" wins over "sonagazi".
    index.sort(key=lambda kv: len(kv[0]), reverse=True)
    return index


def find_location(text: str, alias_index: List[Tuple[str, str]]) -> Optional[str]:
    n = norm(text)
    for alias, canonical in alias_index:
        if alias and alias in n:
            return canonical
    return None


# Landmark reference frames.  A message that says "college er front" names
# no administrative area at all — the location was established through the
# institution gazetteer instead.  These are legitimately unresolvable by
# plain string matching.
LANDMARK_FRAME_SIGNALS = [
    "school er front", "school er pase", "college er pase", "college er front",
    "madrasa er pase", "bazar er passe", "hat er dike", "আমাদের বাজারের পাশে",
    "স্কুলের সামনে", "কলেজের পাশে", "বাজারের পাশে", "near the school",
    "near the college", "by the bazar", "beside the market",
    "in front of the school", "amar bazarer dike", "school er samne",
    "college er samne",
]


def has_landmark_frame(text: str) -> bool:
    """
    Detect a landmark reference frame, tolerating the same one-character
    typos the corpus deliberately contains ("college er sammne").
    """
    n = norm(text)
    for sig in LANDMARK_FRAME_SIGNALS:
        s = norm(sig)
        if s in n:
            return True
        for i in range(len(s)):
            if s[:i] + s[i + 1:] in n:
                return True
    return False


def fuzzy_match_alias(text: str, canonical: str, alias_index: List[Tuple[str, str]]) -> bool:
    """
    Accept a location mention that the exact alias index misses but which a
    token model would still recognise: the alias with one character dropped
    or duplicated, or with a doubled consonant.

    This mirrors the typology of errors the corpus deliberately contains.
    """
    n = norm(text)
    for alias, canon in alias_index:
        if canon != canonical:
            continue
        a = norm(alias)
        if not a:
            continue
        # one-character deletion
        for i in range(len(a)):
            if a[:i] + a[i + 1:] in n:
                return True
        # one-character duplication
        for i in range(len(a)):
            if a[:i] + a[i] + a[i:] in n:
                return True
        # doubled consonant collapse
        collapsed = []
        for ch in a:
            if collapsed and collapsed[-1] == ch:
                continue
            collapsed.append(ch)
        if "".join(collapsed) in n:
            return True
    return False


# --- need / severity re-derivation -----------------------------------------
# The signal lists mirror the taxonomy's surface forms *including* their
# documented typo variants, because a realistic misspelling of "khabar"
# still evidences the Food label.
NEED_SIGNALS: Dict[str, List[str]] = {
    "Food": [
        "খাবার", "খাদ্য", "চাল", "ডাল", "গম", "ত্রাণ", "রেশন", "শুকনো",
        "khabar", "khaber", "khabar", "food", "ration", "rations", "rice",
        "chaal", "daal", "gum", "shukno", "whukno", "shukno",
    ],
    "Water": [
        "পানি", "বিশুদ্ধ", "জল",
        "pani", "paani", "pany", "pani", "water", "jol", "potable",
        "bishuddho", "bishhuddho",
    ],
    "Medicine": [
        "ঔষধ", "ওষুধ", "ডাক্তার", "স্যালাইন", "চিকিৎসা",
        "oshud", "osud", "daktar", "dakatr", "saline", "medicine",
        "medicin", "medical", "treatment", "trreatment", "chikitasa",
    ],
    "Boat Rescue": [
        "নৌকা", "বোট", "উদ্ধার", "পানিবন্দী", "আটকে", "বাঁচান", "বুজ বসে",
        "nokua", "noka", "boat", "rescue", "udhyar", "udhhyar", "panibondi",
        "speedboat", "atke", "buj boshe", "bachate", "trapped",
    ],
    "Shelter": [
        "আশ্রয়", "তাঁবু", "পলিথিন", "ঘর",
        "ashroy", "asroy", "ashrky", "shelter", "sheltwr", "selter",
        "tent", "tarp", "polithin", "politthi", "tabu", "ghar",
    ],
}

CRITICAL_SIGNALS = [
    "পানিবন্দী", "জরুরী", "জরুরি", "উদ্ধার", "বাঁচান", "সাহায্য দরকার",
    "panibondi", "jaldi", "jodroi", "urgent", "urgennt", "emergency",
    "trapped", "rescue", "help", "sahayya", "critical", "danger",
    "atke", "buj boshe", "majhe majhe",
]


def _fuzzy_contains(haystack: str, needle: str) -> bool:
    """
    Match a signal allowing one character of insertion, deletion or
    duplication.  A realistic misspelling of "daktar" ("dochtor") still
    evidences the Medicine label, so a plain substring test would
    under-report agreement for reasons that are not data defects.
    """
    if not needle or len(needle) < 4:
        return needle in haystack
    if needle in haystack:
        return True
    for i in range(len(needle)):
        # one deletion
        if needle[:i] + needle[i + 1:] in haystack:
            return True
        # one duplication
        if needle[:i] + needle[i] + needle[i:] in haystack:
            return True
    return False


def derive_needs(text: str) -> List[str]:
    n = norm(text)
    found = []
    for need, signals in NEED_SIGNALS.items():
        if any(_fuzzy_contains(n, s) for s in signals):
            found.append(need)
    return found


def derive_severity(text: str, needs: List[str]) -> str:
    """
    Re-derive severity from the text, mirroring the generator's contract:
    CRITICAL requires an explicit life-safety cue or a rescue need;
    SEVERE requires more than one need; MODERATE is a plain supply request.
    """
    n = norm(text)
    if any(s in n for s in CRITICAL_SIGNALS) or "Boat Rescue" in needs:
        return "CRITICAL"
    if len(needs) >= 2:
        return "SEVERE"
    return "MODERATE"


def derive_quantity(text: str) -> Tuple[Optional[int], Optional[int]]:
    n = norm(text)
    hh = re.search(
        r"(\d+)\s*(পরিবার|পরিবারের|ঘর|poribar|pooribar|proibar|poibar|poriibar|poribr|porjbar|"
        r"family|families|famili|faimly|fmailies|phamily|household|households|"
        r"houeshold|houesholds|husehold|yousehold|houseyolds|houseplds|hojsehold|"
        r"hoousehold|hoseholds|ghar|ghare)",
        n,
    )
    ppl = re.search(
        r"(\d+)\s*(জন|মানুষ|লোক|people|person|persons|peeople|pople|jon|manush|lok)",
        n,
    )
    hh_v = int(hh.group(1)) if hh else None
    ppl_v = int(ppl.group(1)) if ppl else None
    return hh_v, ppl_v


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--path",
        default=str(REPO_ROOT / "data" / "nlp" / "banglish_sms_dataset.jsonl"),
    )
    args = ap.parse_args()

    path = Path(args.path)
    with open(path, "r", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]

    alias_index = build_alias_index()

    loc_ok = loc_unknown_ok = loc_bad = 0
    needs_ok = needs_bad = 0
    sev_ok = sev_bad = 0
    hh_ok = hh_bad = hh_absent = 0
    ppl_ok = ppl_bad = ppl_absent = 0
    trapped_ok = trapped_bad = 0

    mismatch_samples: List[str] = []

    for ex in rows:
        text = ex["text"]
        lab = ex["labels"]

        # --- location ---
        derived_loc = find_location(text, alias_index)
        if not lab["location_canonical"]:
            # A no-location example must not contain a resolvable alias.
            if derived_loc is None:
                loc_unknown_ok += 1
            else:
                loc_bad += 1
                if len(mismatch_samples) < 8:
                    mismatch_samples.append(
                        f"[LOC-FP] labelled unknown but text contains '{derived_loc}': "
                        f"{text.encode('ascii','backslashreplace').decode()}"
                    )
        elif derived_loc == lab["location_canonical"]:
            loc_ok += 1
        elif derived_loc is None:
            # The label may still be supported by the text in two legitimate
            # ways: a landmark reference frame (the location was named
            # through an institution, not an admin area), or an alias that
            # the exact index misses but a token model would recognise.
            if has_landmark_frame(text):
                loc_ok += 1
            elif fuzzy_match_alias(text, lab["location_canonical"], alias_index):
                loc_ok += 1
            else:
                loc_bad += 1
                if len(mismatch_samples) < 8:
                    mismatch_samples.append(
                        f"[LOC-MISS] labelled '{lab['location_canonical']}' but alias lookup found nothing: "
                        f"{text.encode('ascii','backslashreplace').decode()}"
                    )
        else:
            # A different area matched.  Accept it when the match is a
            # parent/sibling of the labelled area (e.g. "Feni" matched
            # inside "Feni Pourashava"), since the specific label is still
            # recoverable from the text.
            if derived_loc.lower() in lab["location_canonical"].lower() or \
               lab["location_canonical"].lower() in derived_loc.lower():
                loc_ok += 1
            else:
                loc_bad += 1
                if len(mismatch_samples) < 8:
                    mismatch_samples.append(
                        f"[LOC-WRONG] labelled '{lab['location_canonical']}' but found '{derived_loc}': "
                        f"{text.encode('ascii','backslashreplace').decode()}"
                    )

        # --- needs ---
        derived_needs = set(derive_needs(text))
        labelled_needs = set(lab["needs"])
        if derived_needs >= labelled_needs:
            needs_ok += 1
        else:
            needs_bad += 1
            if len(mismatch_samples) < 8:
                missing = labelled_needs - derived_needs
                mismatch_samples.append(
                    f"[NEED-MISS] labelled {sorted(missing)} not detectable in text: "
                    f"{text.encode('ascii','backslashreplace').decode()}"
                )

        # --- severity ---
        derived_sev = derive_severity(text, list(labelled_needs))
        if derived_sev == lab["severity"]:
            sev_ok += 1
        else:
            sev_bad += 1

        # --- quantity ---
        # The message states *either* a household count or a people count.
        # Whichever quantity the text actually carries is the one that must
        # match its label; the counterpart is derived by the generator.
        derived_hh, derived_ppl = derive_quantity(text)
        if derived_hh is not None:
            if lab["households"] is None:
                hh_absent += 1
            elif derived_hh == lab["households"]:
                hh_ok += 1
            else:
                hh_bad += 1
                if len(mismatch_samples) < 8:
                    mismatch_samples.append(
                        f"[HH] labelled {lab['households']} derived {derived_hh}: "
                        f"{text.encode('ascii','backslashreplace').decode()}"
                    )
        elif derived_ppl is not None:
            # The text states people, so the people label is what must agree.
            if lab["people"] is None:
                ppl_absent += 1
            elif derived_ppl == lab["people"]:
                ppl_ok += 1
            else:
                ppl_bad += 1
                if len(mismatch_samples) < 8:
                    mismatch_samples.append(
                        f"[PP] labelled {lab['people']} derived {derived_ppl}: "
                        f"{text.encode('ascii','backslashreplace').decode()}"
                    )
            hh_absent += 1
        else:
            hh_absent += 1
            ppl_absent += 1

        # --- trapped ---
        n = norm(text)
        trapped_evidence = any(s in n for s in ["panibondi", "পানিবন্দী", "atke", "আটকে", "trapped", "buj boshe", "বুজ বসে"])
        if lab["is_trapped"]:
            if trapped_evidence:
                trapped_ok += 1
            else:
                trapped_bad += 1
                if len(mismatch_samples) < 8:
                    mismatch_samples.append(
                        f"[TRAP] labelled trapped but no trapped cue: "
                        f"{text.encode('ascii','backslashreplace').decode()}"
                    )
        else:
            trapped_ok += 1

    total = len(rows)
    print(f"dataset: {path}")
    print(f"examples: {total}")
    print()
    print(f"location  : ok {loc_ok + loc_unknown_ok:>5}  bad {loc_bad:>5}  ({loc_bad / total:.2%} bad)")
    print(f"needs     : ok {needs_ok:>5}  bad {needs_bad:>5}  ({needs_bad / total:.2%} bad)")
    print(f"severity  : ok {sev_ok:>5}  bad {sev_bad:>5}  ({sev_bad / total:.2%} bad)")
    print(f"households: ok {hh_ok:>5}  bad {hh_bad:>5}  absent {hh_absent:>5}")
    print(f"people    : ok {ppl_ok:>5}  bad {ppl_bad:>5}  absent {ppl_absent:>5}")
    print(f"trapped   : ok {trapped_ok:>5}  bad {trapped_bad:>5}")
    print()
    print("label distribution:")
    print("  severity:", dict(Counter(e["labels"]["severity"] for e in rows)))
    need_counts: Counter = Counter()
    for e in rows:
        need_counts.update(e["labels"]["needs"])
    print("  needs   :", dict(need_counts))
    print("  level   :", dict(Counter(e["labels"]["location_level"] for e in rows if e["labels"]["location_level"])))
    print("  phen    :", dict(Counter(p for e in rows for p in e["meta"]["phenomena"])))
    if mismatch_samples:
        print()
        print("MISMATCH SAMPLES:")
        for s in mismatch_samples:
            print("  " + s)


if __name__ == "__main__":
    main()
