"""
ReliefNet — Learned SMS reading.

A fine-tuned encoder (scripts/nlp/sms_model.py) reads a message: which words
name a place, which numbers count families or people, and which of nine facts
the message states. The place is then looked up in backend/app/nlp/places.py
and the severity follows from the facts by backend/app/core/severity.py.

  * Loaded on first use and kept for the life of the process.
  * If torch, the weights or their metadata are missing, `available` is False
    and `parse_sms_report` uses the keyword rules. The API never fails
    because the model is absent.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.app.core.severity import decide_severity
from backend.app.nlp.places import find_place
from scripts.model_weights import resolve
from backend.app.sms.parser import PEOPLE_PER_HOUSEHOLD, normalize_bangla_digits

logger = logging.getLogger(__name__)

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
ARCHITECTURE = "clues-v2"

# How sure the model must be that a message states a fact.
CLUE_FLOOR = 0.5
# Counts above this are phone numbers or money, not people.
MAX_COUNT = 1_000_000


class NLUUnavailableError(RuntimeError):
    """Raised when the learned model cannot be used for inference."""


def _artifacts_dir() -> Path:
    """The weights folder, honouring the settings override."""
    from backend.app.core.config import settings

    return Path(settings.NLP_ARTIFACTS_DIR) if settings.NLP_ARTIFACTS_DIR else ARTIFACTS_DIR


@dataclass
class NluPrediction:
    """What the model read in one message."""

    location: Optional[str] = None
    location_level: Optional[str] = None
    location_span: Optional[str] = None
    division: Optional[str] = None
    district: Optional[str] = None
    upazila: Optional[str] = None
    union: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    location_confidence: str = "LOW"
    needs: List[str] = field(default_factory=list)
    severity: str = "LOW"
    households: Optional[int] = None
    people: Optional[int] = None
    is_trapped: bool = False
    is_urgent: bool = False
    # How sure the model is of each fact, 0 to 1.
    scores: Dict[str, float] = field(default_factory=dict)

    def to_parser_contract(self, sender: str, raw_message: str) -> Dict[str, Any]:
        """The same shape as backend.app.sms.parser.parse_sms_report."""
        missing = [name for name, value in (("location", self.location), ("needs", self.needs), ("people", self.households)) if not value]
        return {
            "raw_message": raw_message,
            "sender": sender,
            "location": self.location,
            "division": self.division,
            "district": self.district,
            "upazila": self.upazila,
            "union": self.union,
            "lat": self.lat,
            "lon": self.lon,
            "location_confidence": self.location_confidence,
            "need_types": list(self.needs),
            "need_type_string": ", ".join(self.needs),
            "severity": self.severity,
            "people_affected": self.people,
            "households_affected": self.households,
            "is_urgent": self.is_urgent,
            "missing_fields": missing,
            "is_trapped": self.is_trapped,
        }


def _count(words: str) -> Optional[int]:
    """The number a marked piece of text states, in digits or as a word."""
    digits = re.search(r"\d+", normalize_bangla_digits(words).replace(",", ""))
    if digits:
        n = int(digits.group())
        return n if 0 < n <= MAX_COUNT else None
    from scripts.nlp.phrases import NUMBER_WORDS

    words = " ".join(words.lower().split())
    return next((n for n, forms in NUMBER_WORDS.items() if words in forms), None)


class SmsNluEngine:
    """The loaded model. Use :func:`get_engine`, which keeps one per process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded = False
        self._model = None
        self._tokenizer = None
        self._meta: Dict[str, Any] = {}
        self._unavailable_reason: Optional[str] = None

    @property
    def available(self) -> bool:
        """True when the weights are really loaded, not merely present as a file."""
        self._load()
        return self._model is not None

    @property
    def unavailable_reason(self) -> Optional[str]:
        return self._unavailable_reason

    @property
    def meta(self) -> Dict[str, Any]:
        return dict(self._meta)

    def _load(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            try:
                self._load_from(_artifacts_dir())
            except Exception as exc:
                logger.warning("SMS model not loaded; using keyword rules: %s", exc)
                self._unavailable_reason = f"failed to load model: {exc}"
                self._model = None
            finally:
                self._loaded = True

    def _load_from(self, folder: Path) -> None:
        for name in ("model_state.pt", "model_meta.json"):
            if not (folder / name).exists():
                raise NLUUnavailableError(f"{name} missing in {folder}")
        weights = resolve(folder / "model_state.pt")
        if not weights.is_file():
            raise NLUUnavailableError("the weights were not downloaded; run python -m scripts.model_weights")
        meta = json.loads((folder / "model_meta.json").read_text(encoding="utf-8"))
        if meta.get("architecture") != ARCHITECTURE:
            raise NLUUnavailableError(f"weights are for {meta.get('architecture', 'an older model')}, not {ARCHITECTURE}")

        import torch
        from transformers import AutoTokenizer

        from scripts.nlp.sms_model import SmsModel

        state = torch.load(weights, map_location="cpu", weights_only=True)
        model = SmsModel(str(folder / "encoder"), pretrained=False)
        # Stored in half precision, run in full.
        model.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in state.items()})
        model.eval()
        self._tokenizer = AutoTokenizer.from_pretrained(str(folder / "tokenizer"))
        self._meta = meta
        self._model = model

    def predict(self, text: str) -> NluPrediction:
        """Read one message."""
        self._load()
        if self._model is None:
            raise NLUUnavailableError(self._unavailable_reason or "model unavailable")

        import torch

        from scripts.nlp.sms_data import clean

        text = clean(text)
        enc = self._tokenizer(text, truncation=True, max_length=self._meta["max_length"], return_offsets_mapping=True)
        with torch.no_grad():
            tag_logits, clue_logits = self._model(torch.tensor([enc["input_ids"]]), torch.tensor([enc["attention_mask"]]))
        chance = dict(zip(self._meta["clues"], torch.sigmoid(clue_logits[0]).tolist()))
        stated = {clue for clue, p in chance.items() if p >= CLUE_FLOOR}
        if "trapped" in stated:
            stated.add("Boat Rescue")
        needs = [clue for clue in self._meta["clues"][:5] if clue in stated]

        marked = self._marked_words(tag_logits[0].softmax(-1), enc["offset_mapping"], text)
        counts = {
            kind: next((n for words, _ in marked[kind] if (n := _count(words))), None) for kind in ("HOUSEHOLDS", "PEOPLE")
        }
        households, people = counts["HOUSEHOLDS"], counts["PEOPLE"]
        if households and not people:
            people = households * PEOPLE_PER_HOUSEHOLD
        elif people and not households:
            households = max(1, people // PEOPLE_PER_HOUSEHOLD)

        place = find_place(words for words, _ in marked["PLACE"]) or {}
        severity = decide_severity(needs, "trapped" in stated, "danger" in stated, "ill" in stated, "flood" in stated)
        sureness = min((p for _, p in marked["PLACE"]), default=0.0)
        return NluPrediction(
            location=place.get("canonical"),
            location_level=place.get("level"),
            location_span=", ".join(words for words, _ in marked["PLACE"]) or None,
            **{k: place.get(k) for k in ("division", "district", "upazila", "union", "lat", "lon")},
            location_confidence="LOW" if not place else "HIGH" if sureness >= 0.8 else "MEDIUM",
            needs=needs,
            severity=severity,
            households=households,
            people=people,
            is_trapped="trapped" in stated,
            is_urgent=severity == "CRITICAL",
            scores=chance,
        )

    def _marked_words(self, probs, offsets, text: str) -> Dict[str, List[Tuple[str, float]]]:
        """{kind: [(words, how sure)]} from the tag of each word piece."""
        out: Dict[str, List[Tuple[str, float]]] = {"PLACE": [], "HOUSEHOLDS": [], "PEOPLE": []}
        runs: List[List[Any]] = []  # [kind, start, end, sureness]
        for (start, end), row in zip(offsets, probs):
            if end <= start:
                continue
            sure, tag = row.max(-1)
            begins, _, kind = self._meta["tags"][int(tag)].partition("-")
            continues = runs and runs[-1][0] == kind and runs[-1][4]
            if kind and continues and (begins == "I" or start == runs[-1][2]):
                runs[-1][2] = end
                runs[-1][3] = min(runs[-1][3], float(sure))
            elif kind:
                runs.append([kind, start, end, float(sure), True])
            elif runs:
                runs[-1][4] = False
        for kind, start, end, sure, _ in runs:
            # Finish a word the tags stopped halfway through.
            if kind == "PLACE":
                while end < len(text) and (text[end].isalnum() or "\u0980" <= text[end] <= "\u09ff"):
                    end += 1
                while start > 0 and (text[start - 1].isalnum() or "\u0980" <= text[start - 1] <= "\u09ff"):
                    start -= 1
            out[kind].append((text[start:end].strip(), sure))
        return out


def _model_enabled() -> bool:
    """Read the NLP_MODEL_ENABLED setting, defaulting to enabled."""
    try:
        from backend.app.core.config import settings

        return bool(settings.NLP_MODEL_ENABLED)
    except Exception:  # pragma: no cover - config is optional at import time
        return True


# ---------------------------------------------------------------------------
# Module-level engine
# ---------------------------------------------------------------------------
_ENGINE: Optional[SmsNluEngine] = None
_ENGINE_LOCK = threading.Lock()


def get_engine() -> SmsNluEngine:
    """Return the process-wide NLU engine, constructing it on first call."""
    global _ENGINE
    if _ENGINE is None:
        with _ENGINE_LOCK:
            if _ENGINE is None:
                _ENGINE = SmsNluEngine()
    return _ENGINE


def parse_sms_report(sender: str, raw_message: str) -> Dict[str, Any]:
    """
    Read a message with the model, or with the keyword rules when it is off or
    unavailable. `parser` says which: "MODEL" or "RULES".
    """
    from backend.app.sms.parser import parse_sms_report as rules_parse

    if _model_enabled():
        engine = get_engine()
        if engine.available:
            try:
                return {**engine.predict(raw_message).to_parser_contract(sender, raw_message), "parser": "MODEL"}
            except Exception as exc:
                logger.warning("model inference failed; using rules: %s", exc)
    return {**rules_parse(sender, raw_message), "parser": "RULES"}
