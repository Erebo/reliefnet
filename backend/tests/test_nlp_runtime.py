"""The learned SMS reader, with its real weights.

The reader falls back to keyword rules when its weights are missing or broken.
That is right in production but hides the failure, so these tests make it
loud. They are skipped when the weights are not checked out.
"""

import json
from pathlib import Path

import pytest

pytest.importorskip("torch")

from backend.app.core.severity import decide_severity
from backend.app.nlp.inference import ARCHITECTURE, SmsNluEngine, get_engine, parse_sms_report
from backend.app.nlp.places import find_place

REPO_ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = REPO_ROOT / "backend" / "app" / "nlp" / "artifacts"


def _weights_present() -> bool:
    weights = ARTIFACTS / "model_state.pt"
    # A git-lfs pointer is a few hundred bytes.
    return weights.exists() and weights.stat().st_size > 1_000_000


needs_weights = pytest.mark.skipif(not _weights_present(), reason="model weights are not checked out")


def read(message: str) -> dict:
    parsed = parse_sms_report("", message)
    assert parsed["parser"] == "MODEL"
    return parsed


@needs_weights
def test_the_weights_load():
    engine = get_engine()
    assert engine.available, engine.unavailable_reason


@needs_weights
def test_metadata_matches_the_code():
    from scripts.nlp.sms_data import CLUES, TAGS

    meta = json.loads((ARTIFACTS / "model_meta.json").read_text(encoding="utf-8"))
    assert meta["architecture"] == ARCHITECTURE
    assert meta["clues"] == CLUES
    assert meta["tags"] == TAGS


@needs_weights
@pytest.mark.parametrize("message", ["hello", "ok thanks", "kemon achen", "please come"])
def test_nothing_is_invented(message):
    parsed = read(message)
    assert parsed["location"] is None
    assert parsed["need_types"] == []
    assert parsed["households_affected"] is None
    assert parsed["severity"] == "LOW"


@needs_weights
def test_any_count_is_read_in_digits_or_words():
    assert read("Sonagazi e 37 poribar, oshudh lagbe")["households_affected"] == 37
    assert read("Sonagazi e 37 poribar, oshudh lagbe")["people_affected"] is None
    assert read("সোনাগাজীতে ১২৩ পরিবারের খাবার দরকার")["households_affected"] == 123
    assert read("dosh ta poribar er khabar lagbe")["households_affected"] == 10
    assert read("amra 7 jon chade atke achi")["people_affected"] == 7
    assert read("amra 7 jon chade atke achi")["households_affected"] is None


@needs_weights
def test_a_need_that_is_met_is_not_a_need():
    assert read("khabar ache, kintu khawar pani nai")["need_types"] == ["Water"]


@needs_weights
def test_flood_water_is_not_a_request_for_drinking_water():
    parsed = read(
        "জরুরী সাহায্য দরকার! পরশুরাম বাজারে পানি বুক সমান। "
        "১০ পরিবার ঘরে আটকে আছে, দ্রুত উদ্ধার বোট পাঠান।"
    )
    assert parsed["upazila"] == "Parshuram"
    assert parsed["need_types"] == ["Boat Rescue"]
    assert parsed["households_affected"] == 10
    assert parsed["severity"] == "CRITICAL"


@needs_weights
def test_severity_follows_the_one_definition():
    engine = get_engine()
    for message in ("khabar nai", "khabar ar oshudh lagbe", "amra atke achi", "pani bartese", "baccar onek jor", "dhonnobad"):
        p = engine.predict(message)
        sure = {clue for clue, chance in p.scores.items() if chance >= 0.5}
        assert p.severity == decide_severity(
            p.needs, "trapped" in sure, "danger" in sure, "ill" in sure, "flood" in sure
        )


@needs_weights
def test_places_across_the_country_are_found():
    assert read("chilmari te khabar lagbe")["district"] == "Kurigram"
    assert read("shonagaji te khabar lagbe")["upazila"] == "Sonagazi"


def test_golden_set():
    """Accuracy floors on the hand-written messages, which are never trained on."""
    if not _weights_present():
        pytest.skip("model weights are not checked out")
    rows = [json.loads(line) for line in (REPO_ROOT / "data/nlp/golden_set.jsonl").open(encoding="utf-8")]
    parsed = [read(row["text"]) for row in rows]
    located = [(p, r) for p, r in zip(parsed, rows) if r["labels"]["location_canonical"]]
    assert sum(p["location"] == r["labels"]["location_canonical"] for p, r in located) / len(located) >= 0.85
    assert sum(p["households_affected"] == r["labels"]["households"] for p, r in zip(parsed, rows)) / len(rows) >= 0.85
    assert sum(p["severity"] == r["labels"]["severity"] for p, r in zip(parsed, rows)) / len(rows) >= 0.70


def test_weights_of_an_older_model_are_refused(tmp_path, monkeypatch):
    """They would load as a file and answer nonsense."""
    from backend.app.core.config import settings

    (tmp_path / "model_state.pt").write_bytes(b"x")
    (tmp_path / "model_meta.json").write_text(json.dumps({"base_model": "csebuetnlp/banglabert"}))
    monkeypatch.setattr(settings, "NLP_ARTIFACTS_DIR", str(tmp_path))
    engine = SmsNluEngine()
    assert engine.available is False
    assert "older model" in engine.unavailable_reason


@pytest.mark.parametrize("spans, expected", [
    (["sonagaji te"], ("Sonagazi", "Feni")),
    (["ফুলগাজিতে"], ("Fulgazi", "Feni")),
    (["গোয়াইনঘাট"], ("Gowainghat", "Sylhet")),
    (["chilmari"], ("Chilmari", "Kurigram")),
    (["companiganj", "sylhet"], ("Companiganj", "Sylhet")),
    (["feni"], ("Feni", "Feni")),
    (["কুড়িগ্রামের চিলমারীতে"], ("Chilmari", "Kurigram")),
    (["gowainghat jaoar"], ("Gowainghat", "Sylhet")),
    (["kaliganj", "satkhira"], ("Kaliganj", "Satkhira")),
])
def test_place_lookup(spans, expected):
    place = find_place(spans)
    assert (place["canonical"], place["district"]) == expected


@pytest.mark.parametrize("spans", [["kaliganj"], ["school"], ["sadar"], ["amader gram"], []])
def test_place_lookup_does_not_guess(spans):
    """Kaliganj is in several districts; the others name no place."""
    assert find_place(spans) is None
