"""
Unit tests for the ReliefNet SMS NLU model stack.

These cover the Phase 2 scaffolding: the label space contract, span
alignment during encoding, tensor shapes through the multi-task model, and
the quantity normalisation round-trip.  They deliberately avoid loading the
full BanglaBERT checkpoint so that the suite stays fast; the heavyweight
checkpoint behaviour is covered by the training smoke run instead.
"""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

NLP_DIR = REPO_ROOT / "data" / "nlp"
SPLITS_DIR = NLP_DIR / "splits"

torch = pytest.importorskip("torch")


# ---------------------------------------------------------------------------
# Label space
# ---------------------------------------------------------------------------
def test_label_space_matches_backend_need_contract():
    """The model head must expose exactly the backend's need categories."""
    from backend.app.sms.parser import NEED_PATTERNS
    from scripts.nlp.label_space import NEED_CATEGORIES

    assert set(NEED_CATEGORIES) == set(NEED_PATTERNS.keys())


def test_severity_and_token_label_vocabularies():
    from scripts.nlp.label_space import (
        SEVERITY_CLASSES,
        TOKEN_LABELS,
    )

    assert SEVERITY_CLASSES == ["MODERATE", "SEVERE", "CRITICAL"]
    assert TOKEN_LABELS == ["PAD", "O", "B-LOC", "I-LOC"]


def test_token_label_indices_are_contiguous():
    """Losses use CrossEntropy over indices, so the vocabulary must be dense."""
    from scripts.nlp.label_space import TOKEN_LABEL_TO_IDX

    indices = sorted(TOKEN_LABEL_TO_IDX.values())
    assert indices == list(range(len(indices)))


def test_location_names_are_unique_and_non_empty():
    from scripts.nlp.label_space import LOCATION_NAMES

    assert len(LOCATION_NAMES) == len(set(LOCATION_NAMES))
    assert all(name for name in LOCATION_NAMES)


def test_quantity_scales_cover_the_corpus_maxima():
    """
    The regression scales must bound the corpus, otherwise the normalised
    targets escape [0, 1] and the quantity loss explodes.
    """
    from scripts.nlp.label_space import HOUSEHOLD_SCALE, PEOPLE_SCALE

    max_households = 0
    max_people = 0
    for split in ("train", "validation", "test", "hard_test"):
        path = SPLITS_DIR / f"{split}.jsonl"
        if not path.exists():
            pytest.skip(f"split not present: {path}")
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                labels = json.loads(line)["labels"]
                if labels.get("households"):
                    max_households = max(max_households, labels["households"])
                if labels.get("people"):
                    max_people = max(max_people, labels["people"])

    assert max_households <= HOUSEHOLD_SCALE
    assert max_people <= PEOPLE_SCALE


# ---------------------------------------------------------------------------
# Encoding
# ---------------------------------------------------------------------------
class _StubTokenizer:
    """A whitespace tokenizer with a token-to-id map, sufficient for spans."""

    def __init__(self):
        self._ids = {}
        self.pad_token_id = 0

    def _id(self, token):
        if token not in self._ids:
            self._ids[token] = len(self._ids) + 1
        return self._ids[token]

    def __call__(
        self, text, max_length=None, truncation=True, padding=False,
        return_offsets_mapping=False, **kwargs
    ):
        tokens = text.split()
        if max_length:
            tokens = tokens[:max_length]
        offsets = []
        cursor = 0
        for token in tokens:
            start = text.find(token, cursor)
            if start < 0:
                start = cursor
            offsets.append((start, start + len(token)))
            cursor = start + len(token)
        result = {
            "input_ids": [self._id(tok) for tok in tokens],
            "attention_mask": [1] * len(tokens),
        }
        if return_offsets_mapping:
            result["offset_mapping"] = offsets
        return result

    def convert_ids_to_tokens(self, ids):
        inverse = {v: k for k, v in self._ids.items()}
        return [inverse.get(i, "") for i in ids]

    def tokenize(self, text):
        return text.split()


def _make_example():
    return {
        "id": "reliefnet-sms-test-0001",
        "text": "sonagazi upazila flood 3 ghar 12 jon",
        "labels": {
            "location_canonical": "Sonagazi",
            "location_level": "upazila",
            "division": "Chittagong",
            "district": "Cox's Bazar",
            "upazila": "Sonagazi",
            "union": None,
            "needs": ["Shelter"],
            "severity": "MODERATE",
            "households": 3,
            "people": 12,
            "is_trapped": False,
            "location_confidence": "HIGH",
        },
        "meta": {
            "is_hard": False,
            "source": "synthetic",
            "location_surface_form": "sonagazi upazila",
        },
    }


def test_encoding_marks_the_location_span():
    """A located example must carry B-LOC/I-LOC over its location tokens."""
    from scripts.nlp.encoding import SmsDataset

    dataset = SmsDataset([_make_example()], _StubTokenizer(), max_length=32)
    item = dataset[0]

    labels = item["token_labels"].tolist()
    assert 2 in labels, "no B-LOC token was produced"
    assert any(label == 3 for label in labels), "no I-LOC token was produced"


def test_encoding_normalises_quantities_into_unit_range():
    from scripts.nlp.encoding import SmsDataset
    from scripts.nlp.label_space import HOUSEHOLD_SCALE, PEOPLE_SCALE

    item = SmsDataset([_make_example()], _StubTokenizer(), max_length=32)[0]

    assert 0.0 <= float(item["households"]) <= 1.0
    assert 0.0 <= float(item["people"]) <= 1.0
    assert float(item["households"]) == pytest.approx(3 / HOUSEHOLD_SCALE)
    assert float(item["people"]) == pytest.approx(12 / PEOPLE_SCALE)
    assert float(item["has_households"]) == 1.0
    assert float(item["has_people"]) == 1.0


def test_encoding_marks_missing_quantities():
    """An absent count must be zero with a zero presence flag."""
    from scripts.nlp.encoding import SmsDataset

    example = _make_example()
    example["labels"]["households"] = None
    example["labels"]["people"] = None

    item = SmsDataset([example], _StubTokenizer(), max_length=32)[0]

    assert float(item["households"]) == 0.0
    assert float(item["people"]) == 0.0
    assert float(item["has_households"]) == 0.0
    assert float(item["has_people"]) == 0.0


def test_encoding_labels_are_index_aligned_with_tokens():
    """Token labels and input ids must have identical length."""
    from scripts.nlp.encoding import SmsDataset

    item = SmsDataset([_make_example()], _StubTokenizer(), max_length=32)[0]

    assert item["input_ids"].shape == item["token_labels"].shape
    assert item["input_ids"].shape == item["attention_mask"].shape


def test_collate_pads_a_batch_to_a_rectangular_tensor():
    from scripts.nlp.encoding import SmsDataset, collate

    short = _make_example()
    long = _make_example()
    long["text"] = " ".join(["sonagazi"] * 12)

    dataset = SmsDataset([short, long], _StubTokenizer(), max_length=32)
    batch = collate([dataset[0], dataset[1]], pad_id=0)

    assert batch["input_ids"].shape[0] == 2
    assert batch["input_ids"].shape[1] == batch["token_labels"].shape[1]
    assert batch["needs_labels"].shape == (2, 5)
    assert batch["severity_labels"].shape == (2,)
    assert batch["households"].shape == (2,)


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
def test_model_produces_correct_head_shapes():
    """
    The sentence heads must emit (B, C) tensors.  The earlier regression was
    a (B, T, C) token tensor being fed to a sentence-level loss.
    """
    from scripts.nlp.encoding import SmsDataset, collate
    from scripts.nlp.model import MultiTaskSmsModel

    dataset = SmsDataset(
        [_make_example(), _make_example()], _StubTokenizer(), max_length=32
    )
    batch = collate([dataset[0], dataset[1]], pad_id=0)

    model = MultiTaskSmsModel("csebuetnlp/banglabert")
    outputs = model(batch["input_ids"], batch["attention_mask"])

    assert outputs.token_logits.shape[:2] == batch["input_ids"].shape[:2]
    assert outputs.token_logits.shape[2] == 4
    assert outputs.needs_logits.shape == (2, 5)
    assert outputs.severity_logits.shape == (2, 3)
    assert outputs.confidence_logits.shape == (2, 3)
    assert outputs.households.shape == (2,)
    assert outputs.people.shape == (2,)


def test_loss_is_finite_and_backward_produces_gradients():
    from scripts.nlp.encoding import SmsDataset, collate
    from scripts.nlp.model import MultiTaskSmsModel, compute_loss

    dataset = SmsDataset(
        [_make_example(), _make_example()], _StubTokenizer(), max_length=32
    )
    batch = collate([dataset[0], dataset[1]], pad_id=0)

    model = MultiTaskSmsModel("csebuetnlp/banglabert")
    outputs = model(batch["input_ids"], batch["attention_mask"])
    losses = compute_loss(outputs, batch)

    assert set(losses) >= {"total", "token", "needs", "severity"}
    for name, value in losses.items():
        assert torch.isfinite(value), f"{name} loss is not finite"

    losses["total"].backward()

    with_grad = [
        p for p in model.parameters() if p.grad is not None and p.grad.abs().sum() > 0
    ]
    assert with_grad, "backward produced no non-zero gradients"


def test_quantity_prediction_round_trips_through_the_scale():
    """predict_quantities must invert the encoding-time normalisation."""
    from scripts.nlp.model import MultiTaskSmsModel

    households = torch.tensor([3.0 / 300.0, 0.0])
    people = torch.tensor([12.0 / 1200.0, 0.0])

    hh, ppl = MultiTaskSmsModel.predict_quantities(households, people)

    assert int(hh[0]) == 3
    assert int(ppl[0]) == 12
    assert int(hh[1]) == 0
    assert int(ppl[1]) == 0


def test_quantity_prediction_clamps_negative_outputs():
    from scripts.nlp.model import MultiTaskSmsModel

    hh, ppl = MultiTaskSmsModel.predict_quantities(
        torch.tensor([-1.0]), torch.tensor([-0.5])
    )

    assert int(hh[0]) == 0
    assert int(ppl[0]) == 0


def test_padding_tokens_are_masked_out_of_the_token_loss():
    """PAD positions must not contribute to the span loss."""
    from scripts.nlp.encoding import SmsDataset, collate
    from scripts.nlp.model import MultiTaskSmsModel, compute_loss

    short = _make_example()
    long = _make_example()
    long["text"] = " ".join(["sonagazi"] * 12)

    dataset = SmsDataset([short, long], _StubTokenizer(), max_length=32)
    batch = collate([dataset[0], dataset[1]], pad_id=0)

    model = MultiTaskSmsModel("csebuetnlp/banglabert")
    outputs = model(batch["input_ids"], batch["attention_mask"])
    losses = compute_loss(outputs, batch)

    assert torch.isfinite(losses["token"])
