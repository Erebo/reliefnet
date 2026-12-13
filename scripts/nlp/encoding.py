"""
ReliefNet NLP — Dataset Encoding and Batching.

Converts the JSONL corpus into tokenized tensors for the multi-task model.

The interesting part is the location span alignment: the token label
sequence must mark, for each example, exactly the characters that
constitute the location mention.  Alignment is done against the recorded
*surface form* of the location (the same string that was rendered into the
message), so the span always matches what a reader would point at.

When the location was expressed only through a landmark frame ("college er
front"), no surface form exists in the text; in that case the location task
degenerates to "no span", and the location is carried by the flat
classification head instead.
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import torch
from torch.utils.data import Dataset

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.nlp.label_space import (
    B_LOC,
    CONFIDENCE_TO_IDX,
    HOUSEHOLD_SCALE,
    I_LOC,
    LOCATION_NAMES,
    NEED_TO_IDX,
    O,
    PEOPLE_SCALE,
    SEVERITY_TO_IDX,
    TOKEN_LABEL_TO_IDX,
    household_index,
    people_index,
)


# ---------------------------------------------------------------------------
# Span alignment
# ---------------------------------------------------------------------------
def find_char_span(
    text: str, needle: str, casefold: bool = True
) -> Optional[tuple]:
    """Return (start, end) char offsets of `needle` in `text`, or None."""
    if not needle:
        return None
    hay, nd = (text.lower(), needle.lower()) if casefold else (text, needle)
    idx = hay.find(nd)
    if idx < 0:
        return None
    return idx, idx + len(nd)


def align_token_labels(
    text: str,
    surface: str,
    offsets: Sequence[tuple],
    tokenizer,
) -> List[int]:
    """
    Build the BIO label sequence for one example.

    Tokens that overlap the location surface are labelled B-LOC (first
    overlap) or I-LOC (subsequent overlaps); everything else is O.
    """
    labels = [TOKEN_LABEL_TO_IDX[O]] * len(offsets)
    span = find_char_span(text, surface)
    if span is None:
        return labels

    start, end = span
    in_span = False
    for i, (tok_start, tok_end) in enumerate(offsets):
        if tok_end <= tok_start:      # special tokens have zero width
            continue
        overlaps = tok_start < end and tok_end > start
        if not overlaps:
            in_span = False
            continue
        labels[i] = TOKEN_LABEL_TO_IDX[B_LOC if not in_span else I_LOC]
        in_span = True
    return labels


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------
@dataclass
class SmsExample:
    text: str
    location_surface: str
    location_canonical: str
    needs: List[str]
    severity: str
    households: Optional[int]
    people: Optional[int]
    is_trapped: bool
    confidence: str


class SmsDataset(Dataset):
    def __init__(
        self,
        rows: List[Dict],
        tokenizer,
        max_length: int = 96,
        include_location_target: bool = True,
    ):
        self.tokenizer = tokenizer
        self.max_length = max_length
        self.include_location_target = include_location_target
        self.examples: List[SmsExample] = []

        for row in rows:
            lab = row["labels"]
            meta = row.get("meta", {})
            self.examples.append(
                SmsExample(
                    text=row["text"],
                    location_surface=meta.get("location_surface_form", "") or "",
                    location_canonical=lab.get("location_canonical", "") or "",
                    needs=list(lab.get("needs", [])),
                    severity=lab.get("severity", "MODERATE"),
                    households=lab.get("households"),
                    people=lab.get("people"),
                    is_trapped=bool(lab.get("is_trapped", False)),
                    confidence=lab.get("location_confidence", "LOW"),
                )
            )

    def __len__(self) -> int:
        return len(self.examples)

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        ex = self.examples[idx]
        enc = self.tokenizer(
            ex.text,
            truncation=True,
            max_length=self.max_length,
            return_offsets_mapping=True,
            return_tensors=None,
        )
        offsets = enc.pop("offset_mapping")
        token_labels = align_token_labels(
            ex.text, ex.location_surface, offsets, self.tokenizer
        )

        needs_labels = [0.0] * len(NEED_TO_IDX)
        for need in ex.needs:
            if need in NEED_TO_IDX:
                needs_labels[NEED_TO_IDX[need]] = 1.0

        item = {
            "input_ids": torch.tensor(enc["input_ids"], dtype=torch.long),
            "attention_mask": torch.tensor(
                enc["attention_mask"], dtype=torch.long
            ),
            "token_labels": torch.tensor(token_labels, dtype=torch.long),
            "needs_labels": torch.tensor(needs_labels, dtype=torch.float),
            "severity_labels": torch.tensor(
                SEVERITY_TO_IDX.get(ex.severity, 0), dtype=torch.long
            ),
            "confidence_labels": torch.tensor(
                CONFIDENCE_TO_IDX.get(ex.confidence, 0), dtype=torch.long
            ),
            # Quantities are classified over the discrete value sets, so
            # the target is the *index* of the stated count rather than a
            # scaled number.  A regression would have to land on the exact
            # integer through a continuous output, which it rarely did.
            "households": torch.tensor(
                float(ex.households or 0.0) / HOUSEHOLD_SCALE, dtype=torch.float
            ),
            "people": torch.tensor(
                float(ex.people or 0.0) / PEOPLE_SCALE, dtype=torch.float
            ),
            "household_class_labels": torch.tensor(
                household_index(ex.households) if ex.households else 0,
                dtype=torch.long,
            ),
            "people_class_labels": torch.tensor(
                people_index(ex.people) if ex.people else 0, dtype=torch.long
            ),
            "has_households": torch.tensor(
                float(ex.households is not None), dtype=torch.float
            ),
            "has_people": torch.tensor(
                float(ex.people is not None), dtype=torch.float
            ),
        }
        return item


def collate(batch: List[Dict[str, torch.Tensor]], pad_id: int) -> Dict[str, torch.Tensor]:
    """Pad a list of per-example dicts into a batch."""
    max_len = max(item["input_ids"].size(0) for item in batch)

    out: Dict[str, torch.Tensor] = {}
    for key in ("input_ids", "attention_mask", "token_labels"):
        stacked = []
        for item in batch:
            ids = item[key]
            pad = torch.full(
                (max_len - ids.size(0),), -100 if key == "token_labels" else pad_id,
                dtype=ids.dtype,
            )
            stacked.append(torch.cat([ids, pad]))
        out[key] = torch.stack(stacked)

    for key in (
        "needs_labels", "severity_labels", "confidence_labels",
        "households", "people", "has_households", "has_people",
        "household_class_labels", "people_class_labels",
    ):
        out[key] = torch.stack([item[key] for item in batch])

    return out


def load_rows(path: Path) -> List[Dict]:
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


# ---------------------------------------------------------------------------
# Decoding
# ---------------------------------------------------------------------------
def decode_spans(
    token_ids: Sequence[int],
    offsets: Sequence[tuple],
    label_ids: Sequence[int],
    tokenizer,
    location_names: List[str],
) -> List[str]:
    """
    Convert a BIO tag sequence into location surface strings.

    A span is taken as the text between the first B-LOC and the last I-LOC
    before the next B-LOC.  The returned string is then matched against the
    gazetteer to recover the canonical name; when no canonical name matches
    the raw span text is returned, which the caller can treat as an
    unresolved mention.
    """
    spans: List[str] = []
    current: List[str] = []
    started = False

    for tok_id, (tok_start, tok_end), label in zip(token_ids, offsets, label_ids):
        if label == TOKEN_LABEL_TO_IDX[O]:
            if started:
                spans.append(" ".join(current))
                current = []
                started = False
            continue
        started = True
        current.append(tokenizer.convert_ids_to_tokens(int(tok_id)))

    if started:
        spans.append(" ".join(current))

    return spans
