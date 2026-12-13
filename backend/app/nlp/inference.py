"""
ReliefNet — Learned SMS NLU inference.

This module owns the *model-primary* parsing path: a fine-tuned BanglaBERT
that extracts the location span, the need set, the severity, the affected
counts and the trapped flag from a raw emergency SMS.

Design notes
------------
- **Lazy loading.** The checkpoint is ~450 MB and the tokenizer pulls a
  Hugging Face download, so the engine is constructed on first use and then
  cached for the process lifetime.  Importing this module is cheap.
- **Graceful degradation.** If torch/transformers are missing, or the
  artifacts were never trained, `SmsNluEngine.available` is False and the
  caller falls back to the regex parser.  The backend never hard-fails
  because the model is absent.
- **In-process.** Inference runs inside the API process; there is no sidecar
  or inference server to operate.

The engine mirrors the output contract of
``backend.app.sms.parser.parse_sms_report`` so it can be swapped in without
touching the ingestion pipeline.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"

# Confidence below this on the severity head means the model is not sure and
# the caller should prefer the deterministic rule.
SEVERITY_CONFIDENCE_FLOOR = 0.55

# Thresholds for the multi-label needs head.  A need clears the absolute
# floor, or it is the top-ranked need and clears the relative floor.
NEEDS_THRESHOLD = 0.30
NEEDS_RELATIVE_THRESHOLD = 0.20

_BANGLA_DIGITS = {
    "০": "0", "১": "1", "২": "2", "৩": "3", "৪": "4",
    "৫": "5", "৬": "6", "৭": "7", "৮": "8", "৯": "9",
}

# Mirrors the "is_trapped" cues the corpus grounds the trapped flag in.
_TRAPPED_CUES = (
    "panibondi", "পানিবন্দী", "atke", "আটকে", "trapped", "buj boshe",
    "বুজ বসে", "আটকে আছে",
)

# The regex parser's location defaults are wrong for unknown locations, so
# the model path reports None rather than inventing Sonagazi coordinates.
_NO_LOCATION = {
    "location": None,
    "division": None,
    "district": None,
    "upazila": None,
    "union": None,
    "lat": None,
    "lon": None,
}


class NLUUnavailableError(RuntimeError):
    """Raised when the learned model cannot be used for inference."""


def normalize_bangla_digits(text: str) -> str:
    """Convert Bangla numerals to ASCII digits."""
    return "".join(_BANGLA_DIGITS.get(ch, ch) for ch in text)


def _artifact_paths() -> Tuple[Path, Path]:
    """Resolve the artifact directory, honouring the settings override."""
    directory = ARTIFACTS_DIR
    try:
        from backend.app.core.config import settings

        if settings.NLP_ARTIFACTS_DIR:
            directory = Path(settings.NLP_ARTIFACTS_DIR)
    except Exception:  # pragma: no cover - config is optional at import time
        pass
    return directory / "model_state.pt", directory / "model_meta.json"


@dataclass
class NluPrediction:
    """Structured model output for one message."""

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
    severity: str = "MODERATE"
    households: Optional[int] = None
    people: Optional[int] = None
    is_trapped: bool = False
    is_urgent: bool = False
    scores: Dict[str, float] = field(default_factory=dict)

    def to_parser_contract(self, sender: str, raw_message: str) -> Dict[str, Any]:
        """Render the prediction in the shape the SMS pipeline expects."""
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
            "is_trapped": self.is_trapped,
        }


class SmsNluEngine:
    """
    Lazy wrapper around the fine-tuned multi-task model.

    Use :func:`get_engine` rather than constructing this directly; the
    engine is a process-wide singleton so the checkpoint is loaded once.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded = False
        self._model = None
        self._tokenizer = None
        self._meta: Dict[str, Any] = {}
        self._gazetteer: Dict[str, Any] = {}
        self._location_index: Dict[str, Any] = {}
        self._unavailable_reason: Optional[str] = None

    # -- availability -------------------------------------------------------
    @property
    def available(self) -> bool:
        """
        True when the engine can serve inference requests.

        The check actually loads the checkpoint rather than merely testing
        that the files exist.  A file-existence check is not sufficient:
        a checkpoint saved by a different model architecture loads as a
        file but fails to populate the weights, and reporting the engine as
        available in that state would hide the failure behind the regex
        fallback.
        """
        if self._loaded:
            return self._model is not None
        self._load()
        return self._model is not None

    @staticmethod
    def _check_artifacts() -> bool:
        state_path, meta_path = _artifact_paths()
        return state_path.exists() and meta_path.exists()

    @property
    def unavailable_reason(self) -> Optional[str]:
        return self._unavailable_reason

    @property
    def meta(self) -> Dict[str, Any]:
        return dict(self._meta)

    # -- loading ------------------------------------------------------------
    def _load(self) -> None:
        """Load the checkpoint, tokenizer and gazetteer. Idempotent."""
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            if not self._check_artifacts():
                self._unavailable_reason = (
                    f"model artifacts missing at {_artifact_paths()[0].parent}"
                )
                self._loaded = True
                return
            try:
                import torch
                from transformers import AutoModel, AutoTokenizer

                from scripts.nlp.label_space import (
                    HOUSEHOLD_SCALE,
                    LOCATION_NAMES,
                    PEOPLE_SCALE,
                    SEVERITY_CLASSES,
                    TOKEN_LABELS,
                )
                from scripts.nlp.model import MultiTaskSmsModel
            except ImportError as exc:  # pragma: no cover - env dependent
                self._unavailable_reason = f"torch/transformers unavailable: {exc}"
                self._loaded = True
                return

            try:
                state_path, meta_path = _artifact_paths()
                with open(meta_path, "r", encoding="utf-8") as fh:
                    meta = json.load(fh)
                base_model = meta.get("base_model", "csebuetnlp/banglabert")

                self._tokenizer = AutoTokenizer.from_pretrained(base_model)
                model = MultiTaskSmsModel(base_model)
                state = torch.load(state_path, map_location="cpu")
                model.load_state_dict(state)
                model.eval()

                self._model = model
                self._meta = {
                    **meta,
                    "household_scale": meta.get("household_scale", HOUSEHOLD_SCALE),
                    "people_scale": meta.get("people_scale", PEOPLE_SCALE),
                    "severity_classes": meta.get("severity", SEVERITY_CLASSES),
                    "token_labels": meta.get("token_labels", TOKEN_LABELS),
                    "locations": meta.get("locations", LOCATION_NAMES),
                }
                self._load_gazetteer()
            except Exception as exc:  # pragma: no cover - env dependent
                logger.warning("NLU engine failed to load: %s", exc)
                self._unavailable_reason = f"failed to load model: {exc}"
                self._model = None
            finally:
                self._loaded = True

    def _load_gazetteer(self) -> None:
        """Build the canonical-name -> location record index."""
        try:
            from scripts.nlp.gazetteer import get_gazetteer
        except ImportError:  # pragma: no cover - scripts is repo-local
            logger.warning("gazetteer unavailable; locations will not resolve")
            return

        index: Dict[str, Any] = {}
        for record in get_gazetteer():
            index[record.canonical.lower()] = record
            for alias in record.aliases:
                index.setdefault(alias.lower(), record)
        self._location_index = index
        self._gazetteer = {k: v for k, v in index.items()}

    # -- inference ----------------------------------------------------------
    def predict(self, text: str) -> NluPrediction:
        """Run the model over one message and return a structured prediction."""
        self._load()
        if self._model is None:
            raise NLUUnavailableError(
                self._unavailable_reason or "model unavailable"
            )

        import torch

        from scripts.nlp.model import MultiTaskSmsModel  # noqa: F401

        max_length = int(self._meta.get("max_length", 96))
        enc = self._tokenizer(
            text,
            truncation=True,
            max_length=max_length,
            return_offsets_mapping=True,
            return_tensors=None,
        )
        offsets = enc.pop("offset_mapping")
        input_ids = torch.tensor([enc["input_ids"]], dtype=torch.long)
        attention_mask = torch.tensor([enc["attention_mask"]], dtype=torch.long)

        with torch.no_grad():
            out = self._model.predict(input_ids, attention_mask)

        needs_probs = out["needs_probs"][0]
        severity_probs = out["severity_probs"][0]
        confidence_probs = out["confidence_probs"][0]
        token_logits = out["token_logits"][0]

        needs = self._decode_needs(needs_probs)
        severity, severity_score = self._decode_severity(severity_probs)
        confidence = self._decode_confidence(confidence_probs)
        span = self._decode_location(token_logits, offsets, text)
        location = self._resolve_location(span)

        households = int(out["households"][0])
        people = int(out["people"][0])
        is_trapped = self._detect_trapped(text)

        return NluPrediction(
            location=location["canonical"],
            location_level=location["level"],
            location_span=span,
            division=location["division"],
            district=location["district"],
            upazila=location["upazila"],
            union=location["union"],
            lat=location["lat"],
            lon=location["lon"],
            location_confidence=confidence,
            needs=needs,
            severity=severity,
            households=households or None,
            people=people or None,
            is_trapped=is_trapped,
            is_urgent=severity == "CRITICAL" or is_trapped,
            scores={
                "severity": severity_score,
                "location_confidence": float(confidence_probs.max()),
            },
        )

    # -- decoding helpers ---------------------------------------------------
    @staticmethod
    def _decode_needs(probs) -> List[str]:
        """
        Decode the multi-label needs head.

        The head is trained with a per-need binary objective, so its outputs
        are independent sigmoids rather than a softmax over the five
        categories.  A fixed probability threshold is brittle on a
        fine-tuned encoder, so a need is accepted when it clears the
        absolute floor *or* when it is the model's top-ranked need and
        clears the relative floor.  That keeps a single clear need
        ("chaal" -> Food) from being dropped by a diffuse distribution while
        still suppressing the long tail.
        """
        from scripts.nlp.label_space import NEED_CATEGORIES

        scores = probs.tolist()
        if not scores:
            return []

        ranked = sorted(
            range(len(scores)), key=lambda i: scores[i], reverse=True
        )
        accepted = {
            i for i, score in enumerate(scores) if score >= NEEDS_THRESHOLD
        }
        top = ranked[0]
        if scores[top] >= NEEDS_RELATIVE_THRESHOLD:
            accepted.add(top)

        return [NEED_CATEGORIES[i] for i in sorted(accepted)]

    @staticmethod
    def _decode_severity(probs) -> Tuple[str, float]:
        from scripts.nlp.label_space import SEVERITY_CLASSES

        scores = probs.tolist()
        best = max(range(len(scores)), key=lambda i: scores[i])
        name = SEVERITY_CLASSES[best]
        # A low-confidence severity prediction falls back to MODERATE rather
        # than escalating an alert on a guess.
        if scores[best] < SEVERITY_CONFIDENCE_FLOOR:
            return "MODERATE", scores[best]
        return name, scores[best]

    @staticmethod
    def _decode_confidence(probs) -> str:
        from scripts.nlp.label_space import CONFIDENCE_CLASSES

        scores = probs.tolist()
        best = max(range(len(scores)), key=lambda i: scores[i])
        return CONFIDENCE_CLASSES[best]

    def _decode_location(self, token_logits, offsets, text) -> Optional[str]:
        """Turn the token classification into a location surface string."""
        from scripts.nlp.label_space import TOKEN_LABEL_TO_IDX

        labels = token_logits.argmax(dim=-1).tolist()
        b_loc = TOKEN_LABEL_TO_IDX["B-LOC"]
        i_loc = TOKEN_LABEL_TO_IDX["I-LOC"]

        # Reconstruct the span from the offsets of the tagged tokens.
        tagged = [
            (start, end)
            for label, (start, end) in zip(labels, offsets)
            if label in (b_loc, i_loc) and end > start
        ]
        if not tagged:
            return None
        start = tagged[0][0]
        end = tagged[-1][1]
        return text[start:end].strip() or None

    def _resolve_location(self, span: Optional[str]) -> Dict[str, Any]:
        """Map a decoded span onto a gazetteer record."""
        if not span:
            return dict(_NO_LOCATION, canonical=None, level=None)
        key = span.lower().strip()
        record = self._location_index.get(key)
        if record is None:
            for alias_key, candidate in self._location_index.items():
                if key in alias_key or alias_key in key:
                    record = candidate
                    break
        if record is None:
            return dict(_NO_LOCATION, canonical=None, level=None)
        return {
            "canonical": record.canonical,
            "level": record.level,
            "division": record.division,
            "district": record.district,
            "upazila": record.upazila,
            "union": record.union,
            "lat": record.lat,
            "lon": record.lon,
        }

    @staticmethod
    def _detect_trapped(text: str) -> bool:
        """The trapped flag must be grounded in textual evidence."""
        lowered = normalize_bangla_digits(text).lower()
        return any(cue in lowered for cue in _TRAPPED_CUES)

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
    Model-primary SMS parsing with a regex union and automatic fallback.

    Returns the same dictionary shape as
    ``backend.app.sms.parser.parse_sms_report``.  When the learned model is
    disabled, unavailable, or raises, the regex parser result is returned
    instead and the fallback is logged.

    The two parsers are complementary rather than redundant.  Measured on
    the held-out test split, the model locates the sender far more reliably
    (0.61-0.76 exact vs the regex parser's 0.17-0.32) and grades severity
    better (0.99 vs 0.67), while the regex parser recovers more of the
    needs a message implies (recall 0.62 vs 0.38).  Unioning the need sets
    therefore beats either parser alone on need F1 while keeping the model's
    location and severity advantage.
    """
    if _model_enabled():
        engine = get_engine()
        if engine.available:
            try:
                prediction = engine.predict(raw_message)
                result = prediction.to_parser_contract(sender, raw_message)
                if result["need_types"]:
                    return _merge_with_regex(result, sender, raw_message)
                logger.info("model produced no needs; falling back to regex parser")
            except Exception as exc:
                logger.warning("model inference failed; falling back: %s", exc)

    from backend.app.sms.parser import parse_sms_report as regex_parse

    return regex_parse(sender, raw_message)


def _merge_with_regex(
    result: Dict[str, Any], sender: str, raw_message: str
) -> Dict[str, Any]:
    """
    Union the model's needs with the regex parser's needs.

    The model's location, severity, trapped flag and counts are kept — it is
    the more reliable of the two on those fields.  Only the need set is
    merged, because that is the one field where the regex parser is
    measurably better at not dropping a request.

    The union is only applied when the regex parser actually found a
    location, so a stray keyword match cannot attach a need to an
    otherwise-correct model parse.
    """
    try:
        from backend.app.sms.parser import parse_sms_report as regex_parse

        regex_result = regex_parse(sender, raw_message)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("regex union failed; keeping model result: %s", exc)
        return result

    if not regex_result.get("location"):
        return result

    model_needs = list(result.get("need_types") or [])
    regex_needs = list(regex_result.get("need_types") or [])

    merged: List[str] = []
    for need in model_needs + [n for n in regex_needs if n not in model_needs]:
        if need not in merged:
            merged.append(need)

    if merged == model_needs:
        return result

    result["need_types"] = merged
    result["need_type_string"] = ", ".join(merged)
    return result
