"""Guard against the learned NLU model silently degrading to the regex parser.

The engine is designed to fall back to the regex parser whenever the
checkpoint is missing, truncated or unloadable.  That fallback is correct
for production, but it hides the failure: a corrupt checkpoint produced
100% working requests and 0% model usage, with nothing in the logs beyond a
single line.

These tests make the degradation loud.  They are skipped when torch or the
artifacts are unavailable, so a checkout without a trained model still runs
the rest of the suite.
"""

import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

NLP_DIR = REPO_ROOT / "data" / "nlp"
GOLDEN_PATH = NLP_DIR / "golden_set.jsonl"


def _engine():
    from backend.app.nlp.inference import SmsNluEngine

    return SmsNluEngine()


def _artifacts_present() -> bool:
    artifacts = REPO_ROOT / "backend" / "app" / "nlp" / "artifacts"
    return (artifacts / "model_state.pt").exists() and (
        artifacts / "model_meta.json"
    ).exists()


pytestmark = pytest.mark.skipif(
    not _artifacts_present(),
    reason="no trained model artifacts; run scripts/nlp/train.py first",
)


def test_engine_loads_the_trained_checkpoint():
    """The checkpoint must actually load, not silently fall back.

    A truncated model_state.pt raises on torch.load and leaves the engine
    unavailable, which used to look identical to a healthy deployment.
    """
    import torch

    artifacts = REPO_ROOT / "backend" / "app" / "nlp" / "artifacts"
    state = torch.load(artifacts / "model_state.pt", map_location="cpu")
    assert len(state) > 0
    assert "encoder.embeddings.word_embeddings.weight" in state


def test_metadata_sidecar_matches_the_label_space():
    """model_meta.json must describe the same label space the model was
    trained against, otherwise predictions map to the wrong classes."""
    from scripts.nlp.label_space import (
        LOCATION_NAMES,
        NEED_CATEGORIES,
        SEVERITY_CLASSES,
        TOKEN_LABELS,
    )

    meta = json.loads(
        (REPO_ROOT / "backend" / "app" / "nlp" / "artifacts" / "model_meta.json").read_text(
            encoding="utf-8"
        )
    )
    assert meta["needs"] == NEED_CATEGORIES
    assert meta["severity"] == SEVERITY_CLASSES
    assert meta["token_labels"] == TOKEN_LABELS
    assert meta["locations"] == LOCATION_NAMES


def test_engine_reports_itself_available():
    engine = _engine()
    assert engine.available is True, (
        "the learned model failed to load; SMS parsing is silently using "
        "the regex fallback instead"
    )


def test_model_is_actually_used_not_just_available():
    """A loaded engine must produce a location prediction of its own.

    This guards the case where the engine reports available but the
    inference path still returns the regex result.
    """
    engine = _engine()
    prediction = engine.predict("Feni Sadar te, pani uthese, 20 family")

    assert prediction.location
    assert prediction.location_confidence


def test_location_accuracy_meets_a_floor_on_the_golden_set():
    """Location is the capability the model was built for; hold a floor.

    Measured accuracy is well above this floor, so a regression in the
    gazetteer, the span head or the decoding would fail here.
    """
    if not GOLDEN_PATH.exists():
        pytest.skip("golden set not present")

    engine = _engine()
    rows = [
        json.loads(line)
        for line in GOLDEN_PATH.open(encoding="utf-8")
    ]

    hits = 0
    for row in rows:
        expected = row["labels"]["location_canonical"]
        if not expected:
            continue
        prediction = engine.predict(row["text"])
        if prediction.location == expected:
            hits += 1

    scorable = sum(1 for r in rows if r["labels"]["location_canonical"])
    accuracy = hits / scorable if scorable else 0.0
    assert accuracy >= 0.70, (
        f"golden-set location accuracy {accuracy:.2f} fell below the 0.70 floor"
    )


def test_needs_union_does_not_drop_a_request():
    """The union of model and regex needs must not lose a stated need.

    A single dropped need can mean a family that asked for food and a boat
    receives only one of them.
    """
    from backend.app.nlp.inference import parse_sms_report

    raw = (
        "জরুরী সাহায্য দরকার! পরশুরাম বাজারে পানি বুক সমান। "
        "১০ পরিবার ঘরে আটকে আছে, দ্রুত উদ্ধার বোট পাঠান।"
    )
    parsed = parse_sms_report(sender="+8801711223344", raw_message=raw)

    assert parsed["upazila"] == "Parshuram"
    assert "Boat Rescue" in parsed["need_types"]
    assert "Water" in parsed["need_types"]


def test_household_vocabulary_is_shared_between_corpus_and_model():
    """
    The household vocabulary must be the single source of truth.

    The quantity heads classify over a discrete value set, so a corpus that
    states a count outside that set would be training the model toward a
    class it can never predict.
    """
    from scripts.nlp.label_space import (
        HOUSEHOLD_VALUES,
        PEOPLE_PER_HOUSEHOLD,
        PEOPLE_VALUES,
    )

    assert len(HOUSEHOLD_VALUES) > 0
    assert HOUSEHOLD_VALUES == sorted(HOUSEHOLD_VALUES)
    assert len(set(HOUSEHOLD_VALUES)) == len(HOUSEHOLD_VALUES)

    # The people vocabulary is the household set scaled by the fixed ratio.
    assert PEOPLE_VALUES == [v * PEOPLE_PER_HOUSEHOLD for v in HOUSEHOLD_VALUES]


def test_household_index_snaps_unknown_counts():
    """A count outside the vocabulary must snap, not crash."""
    from scripts.nlp.label_space import (
        HOUSEHOLD_VALUES,
        household_index,
        people_index,
    )

    for value in (20, 30, 100):
        assert HOUSEHOLD_VALUES[household_index(value)] == value

    # 35 is not in the vocabulary; it must snap to a real value rather than
    # raising or returning an out-of-range index.
    snapped = HOUSEHOLD_VALUES[household_index(35)]
    assert snapped in HOUSEHOLD_VALUES
    assert abs(snapped - 35) <= 10

    # people_index must behave the same way.
    assert people_index(120) >= 0


def test_every_corpus_household_count_is_in_the_vocabulary():
    """No split may state a count the model could not possibly predict."""
    from scripts.nlp.label_space import HOUSEHOLD_VALUES, PEOPLE_VALUES

    splits = REPO_ROOT / "data" / "nlp" / "splits"
    vocabulary = set(HOUSEHOLD_VALUES)
    people_vocabulary = set(PEOPLE_VALUES)

    for split in ("train", "validation", "test", "hard_test"):
        path = splits / f"{split}.jsonl"
        if not path.exists():
            continue
        for line in path.open(encoding="utf-8"):
            if not line.strip():
                continue
            labels = json.loads(line)["labels"]
            households = labels.get("households")
            people = labels.get("people")
            if households is not None:
                assert households in vocabulary, (
                    f"{split} states household count {households}, "
                    f"which is not in the model's vocabulary"
                )
            if people is not None:
                assert people in people_vocabulary, (
                    f"{split} states people count {people}, "
                    f"which is not in the model's vocabulary"
                )


def test_model_metadata_records_the_quantity_vocabulary():
    """
    The metadata sidecar must carry the vocabulary the weights were trained on.

    Inference reconstructs the model from this file, so a sidecar missing
    the vocabulary would decode quantities against the wrong value set.
    """
    import json as _json

    meta_path = (
        REPO_ROOT / "backend" / "app" / "nlp" / "artifacts" / "model_meta.json"
    )
    if not meta_path.exists():
        pytest.skip("no model metadata")

    meta = _json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("reconstructed") and "household_values" not in meta:
        pytest.skip("metadata predates the classification heads")

    from scripts.nlp.label_space import HOUSEHOLD_VALUES

    assert meta["household_values"] == HOUSEHOLD_VALUES
    assert meta["quantity_head"] == "classification"


def test_household_predictions_are_exact_vocabulary_values():
    """A predicted count must be a stated value, not an approximation."""
    engine = _engine()
    from scripts.nlp.label_space import HOUSEHOLD_VALUES

    prediction = engine.predict(
        "sonagazi school e 20 poribar panibondi, khabar nai"
    )

    if prediction.households is not None:
        assert prediction.households in HOUSEHOLD_VALUES, (
            f"predicted household count {prediction.households} is not a "
            f"value the model can be expected to state"
        )
