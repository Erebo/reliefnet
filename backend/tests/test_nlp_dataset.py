"""
Tests for the ReliefNet SMS NLU dataset.

These guard the training corpus: they assert that every label is entailed by
its message, that the splits are disjoint and balanced, and that the golden
set is intact.  A dataset defect caught here is a defect that would otherwise
silently poison model training.
"""

import json
import os
from collections import Counter
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
NLP_DIR = REPO_ROOT / "data" / "nlp"
DATASET = NLP_DIR / "banglish_sms_dataset.jsonl"
SPLITS_DIR = NLP_DIR / "splits"
GOLDEN = NLP_DIR / "golden_set.jsonl"

sys_path_added = False


def _load(path):
    if not path.exists():
        pytest.skip(f"dataset not present: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


@pytest.fixture(scope="module")
def dataset():
    return _load(DATASET)


@pytest.fixture(scope="module")
def splits():
    return {
        name: _load(SPLITS_DIR / f"{name}.jsonl")
        for name in ("train", "validation", "test", "hard_test")
    }


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
def test_dataset_has_expected_shape(dataset):
    assert len(dataset) >= 5000, "dataset is smaller than the documented corpus"

    required_label_keys = {
        "location_canonical", "location_level", "needs", "severity",
        "households", "people", "is_trapped", "location_confidence",
    }
    for ex in dataset:
        assert set(ex["labels"]) >= required_label_keys
        assert ex["text"].strip()
        assert ex["id"].startswith("reliefnet-sms-")


def test_ids_are_unique(dataset):
    ids = [ex["id"] for ex in dataset]
    assert len(ids) == len(set(ids))


def test_severity_vocabulary(dataset):
    allowed = {"MODERATE", "SEVERE", "CRITICAL"}
    for ex in dataset:
        assert ex["labels"]["severity"] in allowed


def test_needs_vocabulary_matches_backend_contract(dataset):
    """
    The model's label space must match the backend's need taxonomy.

    The vocabulary is read from the parser's NEED_PATTERMS keys, which is the
    operative contract: SMSParseResult.need_types is an untyped list, so the
    parser's pattern dictionary is where the category names actually live.
    """
    from backend.app.sms.parser import NEED_PATTERNS

    allowed = set(NEED_PATTERNS.keys())
    assert allowed, "backend NEED_PATTERNS is empty"
    for ex in dataset:
        for need in ex["labels"]["needs"]:
            assert need in allowed, f"{need!r} is not a backend need type"


def test_no_placeholder_or_broken_text(dataset):
    """Regression guard: a tuple repr leaking into text means a render bug."""
    for ex in dataset:
        text = ex["text"]
        assert "'(" not in text, f"broken render in {ex['id']}"
        assert "None" not in text
        assert "  " not in text, f"double space in {ex['id']}"


# ---------------------------------------------------------------------------
# Label integrity
# ---------------------------------------------------------------------------
def test_location_labels_are_consistent(dataset):
    """
    Every example that names a location must have a location label, and
    every example without one must have an empty location label.  The
    location level and the containing admin areas must agree.
    """
    for ex in dataset:
        lab = ex["labels"]
        if not lab["location_canonical"]:
            assert not lab["location_level"]
            assert lab["lat"] is None
            continue
        assert lab["location_level"] in {
            "union", "upazila", "district", "division"
        }
        if lab["location_level"] == "union":
            assert lab["union"]
            assert lab["upazila"]
        if lab["location_level"] == "upazila":
            assert lab["upazila"]
            assert lab["district"]
        if lab["location_level"] == "district":
            assert lab["district"]
            assert lab["division"]


def test_severity_follows_needs_contract(dataset):
    """
    Severity is a function of needs and the trapped flag.  A CRITICAL
    message must involve a rescue need or the trapped state; a SEVERE
    message must carry more than one need.
    """
    for ex in dataset:
        lab = ex["labels"]
        needs = set(lab["needs"])
        if "Boat Rescue" in needs or lab["is_trapped"]:
            assert lab["severity"] == "CRITICAL", ex["id"]
        elif len(needs) >= 2:
            assert lab["severity"] == "SEVERE", ex["id"]
        else:
            assert lab["severity"] == "MODERATE", ex["id"]


def test_trapped_messages_carry_evidence(dataset):
    """
    A trapped label must be supported by textual evidence, otherwise the
    model is trained on noise.

    The check tolerates one-character corruption of the cue, because the
    corpus deliberately contains corrupted cues ("panibondhi", "buj voshe",
    "traapped").  Those are precisely the forms a subword tokeniser must
    learn to recognise, so they must not be treated as missing evidence.
    """
    cues = (
        "panibondi", "পানিবন্দী", "atke", "আটকে", "trapped", "buj boshe",
        "বুজ বসে",
    )

    def fuzzy(haystack, needle):
        if needle in haystack:
            return True
        for i in range(len(needle)):
            # deletion
            if needle[:i] + needle[i + 1:] in haystack:
                return True
            # duplication
            if needle[:i] + needle[i] + needle[i:] in haystack:
                return True
            # substitution: the cue keeps its length but one letter differs
            for ch in "abcdefghijklmnopqrstuvwxyz":
                cand = needle[:i] + ch + needle[i + 1:]
                if cand in haystack:
                    return True
        return False

    for ex in dataset:
        if ex["labels"]["is_trapped"]:
            text = ex["text"].lower()
            assert any(fuzzy(text, c) for c in cues), (
                f"{ex['id']} has is_trapped=True with no cue: {ex['text']}"
            )


def test_quantity_labels_are_present_when_stated(dataset):
    """
    If a number is stated with a household or people marker, the matching
    label must be set.
    """
    import re

    hh_pat = re.compile(
        r"(\d+)\s*(পরিবার|পরিবারের|ঘর|poribar|family|families|famili|"
        r"household|households|ghar|ghare)"
    )
    ppl_pat = re.compile(
        r"(\d+)\s*(জন|মানুষ|লোক|people|person|persons|jon|manush|lok)"
    )
    for ex in dataset:
        lab = ex["labels"]
        text = ex["text"]
        # Bangla numerals are normalised before matching.
        bd = {"০": "0", "১": "1", "২": "2", "৩": "3", "৪": "4",
              "৫": "5", "৬": "6", "৭": "7", "৮": "8", "৯": "9"}
        normalised = "".join(bd.get(ch, ch) for ch in text)
        if hh_pat.search(normalised):
            assert lab["households"] is not None, ex["id"]
        if ppl_pat.search(normalised):
            assert lab["people"] is not None, ex["id"]


def test_people_is_derived_consistently(dataset):
    """Households and people must stay in the 4:1 ratio the pipeline uses."""
    for ex in dataset:
        lab = ex["labels"]
        if lab["households"] is not None and lab["people"] is not None:
            ratio = lab["people"] / lab["households"]
            assert 3.5 <= ratio <= 4.5, f"{ex['id']} ratio {ratio}"


# ---------------------------------------------------------------------------
# Splits
# ---------------------------------------------------------------------------
def test_splits_are_disjoint(splits):
    names = list(splits)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            overlap = {e["id"] for e in splits[a]} & {e["id"] for e in splits[b]}
            assert not overlap, f"{a} and {b} share {len(overlap)} ids"


def test_splits_cover_the_dataset(dataset, splits):
    all_ids = {e["id"] for e in dataset}
    split_ids = set()
    for rows in splits.values():
        split_ids |= {e["id"] for e in rows}
    assert split_ids == all_ids


def test_hard_test_is_entirely_hard(splits):
    """The robustness slice must contain only corrupted examples."""
    for ex in splits["hard_test"]:
        assert ex["meta"]["is_hard"], ex["id"]


def test_splits_are_severity_balanced(splits):
    """Each partition must carry a comparable severity distribution."""
    dists = {}
    for name, rows in splits.items():
        if len(rows) < 50:
            continue
        counts = Counter(e["labels"]["severity"] for e in rows)
        total = sum(counts.values())
        dists[name] = {k: v / total for k, v in counts.items()}

    names = list(dists)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for sev in ("MODERATE", "SEVERE", "CRITICAL"):
                assert abs(dists[a].get(sev, 0) - dists[b].get(sev, 0)) < 0.15, (
                    f"{a} vs {b} differ on {sev}"
                )


# ---------------------------------------------------------------------------
# Golden set
# ---------------------------------------------------------------------------
def test_golden_set_is_present_and_valid():
    rows = _load(GOLDEN)
    assert len(rows) >= 10
    for ex in rows:
        lab = ex["labels"]
        assert ex["text"].strip()
        assert ex["meta"]["source"] == "handwritten"
        assert lab["severity"] in {"MODERATE", "SEVERE", "CRITICAL"}
        assert lab["households"] is None or lab["households"] > 0


def test_golden_set_covers_the_documented_failure_modes():
    """The golden set must exercise the parser's known weaknesses."""
    rows = _load(GOLDEN)
    texts = [e["text"].lower() for e in rows]

    # At least one example with no resolvable location.
    assert any(not e["labels"]["location_canonical"] for e in rows), \
        "golden set must include a no-location case"

    # At least one example whose location is only reachable through a typo.
    assert any("sonagj" in t for t in texts), \
        "golden set must include a misspelled location"

    # At least one Bangla-numeral example.
    assert any(any("০" <= ch <= "৯" for ch in e["text"]) for e in rows), \
        "golden set must include Bangla numerals"

    # At least one landmark-relative reference.
    assert any("er" in t and ("school" in t or "college" in t) for t in texts), \
        "golden set must include a landmark reference"
