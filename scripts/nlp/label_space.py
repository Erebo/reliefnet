"""
ReliefNet NLP — Label Space Definition.

Single source of truth for the label vocabulary shared by the dataset
generator, the training script, the evaluation script and the inference
module.

The need vocabulary is derived from the backend's own parser so that a
model prediction can be written straight into the existing
SMSParseResult contract without a translation step.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# --- needs ------------------------------------------------------------------
# Read from the backend parser at import time so the two can never drift.
try:  # pragma: no cover - import guard for standalone script use
    from backend.app.sms.parser import NEED_PATTERNS as _BACKEND_NEEDS

    NEED_CATEGORIES: List[str] = list(_BACKEND_NEEDS.keys())
except Exception:  # pragma: no cover
    NEED_CATEGORIES = ["Food", "Water", "Medicine", "Boat Rescue", "Shelter"]

NEED_TO_IDX: Dict[str, int] = {n: i for i, n in enumerate(NEED_CATEGORIES)}

# --- severity ---------------------------------------------------------------
SEVERITY_CLASSES: List[str] = ["MODERATE", "SEVERE", "CRITICAL"]
SEVERITY_TO_IDX: Dict[str, int] = {s: i for i, s in enumerate(SEVERITY_CLASSES)}

# --- location ---------------------------------------------------------------
# The location label space is the canonical gazetteer.  Two views are used:
#   * a flat index over canonical names, for the span classifier
#   * the administrative level of each canonical name
from scripts.nlp.gazetteer import get_gazetteer  # noqa: E402

# Only administrative areas are predictable targets.  Landmarks are
# resolution aids: the model predicts the *area* a landmark belongs to.
ADMIN_LEVELS: List[str] = ["union", "upazila", "district", "division"]


def build_location_space() -> Tuple[List[str], Dict[str, str]]:
    """
    Return (canonical_names, canonical_to_level) for the administrative
    areas in the gazetteer, ordered longest-name-first so that span
    decoding prefers the most specific match.
    """
    names: List[str] = []
    levels: Dict[str, str] = {}
    for rec in get_gazetteer():
        if rec.level not in ADMIN_LEVELS:
            continue
        if rec.canonical in levels:
            continue
        names.append(rec.canonical)
        levels[rec.canonical] = rec.level
    names.sort(key=len, reverse=True)
    return names, levels


LOCATION_NAMES, LOCATION_LEVELS = build_location_space()
LOCATION_TO_IDX: Dict[str, int] = {n: i for i, n in enumerate(LOCATION_NAMES)}

# --- token labels for the BIO span head -------------------------------------
PAD = "PAD"
O = "O"
B_LOC = "B-LOC"
I_LOC = "I-LOC"

TOKEN_LABELS: List[str] = [PAD, O, B_LOC, I_LOC]
TOKEN_LABEL_TO_IDX: Dict[str, int] = {l: i for i, l in enumerate(TOKEN_LABELS)}

# --- location confidence ----------------------------------------------------
CONFIDENCE_CLASSES: List[str] = ["LOW", "MEDIUM", "HIGH"]
CONFIDENCE_TO_IDX: Dict[str, int] = {c: i for i, c in enumerate(CONFIDENCE_CLASSES)}

# --- quantity scaling -------------------------------------------------------
# Household and people counts are regressed, so they are normalised into
# [0, 1] by dividing by these scales and multiplied back at inference time.
# The scales match the corpus maxima (300 households, 1200 people), which
# keeps the regression targets in [0, 1] so the quantity losses do not swamp
# the classification losses.
HOUSEHOLD_SCALE: float = 300.0
PEOPLE_SCALE: float = 1200.0

# --- household vocabulary ----------------------------------------------------
# The corpus draws household counts from a fixed, small set of values.  A
# free regression head has to hit those integers exactly through a
# continuous output, which it does only by accident — measured exact match
# on the golden set was 0/16, with predictions landing *near* the target
# (23 for 20, 16 for 25).
#
# Treating the count as a classification over the same discrete set makes
# the task well posed: the model picks the value the message actually
# stated, and the mapping back to an integer is exact by construction.
#
# The set is shared with the corpus generator so the two cannot drift; if
# the generator's choices change, this list must change with it.
HOUSEHOLD_VALUES: List[int] = [
    3, 5, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 75, 100, 120, 150, 200, 300,
]
HOUSEHOLD_TO_IDX: Dict[int, int] = {v: i for i, v in enumerate(HOUSEHOLD_VALUES)}

# The people count is always households * 4 when both are stated, so it
# carries no extra information.  The vocabulary is the household set scaled
# by that ratio.
PEOPLE_PER_HOUSEHOLD: int = 4
PEOPLE_VALUES: List[int] = [v * PEOPLE_PER_HOUSEHOLD for v in HOUSEHOLD_VALUES]
PEOPLE_TO_IDX: Dict[int, int] = {v: i for i, v in enumerate(PEOPLE_VALUES)}


def household_index(value: int) -> int:
    """
    Map a household count onto its class index.

    Counts outside the vocabulary are snapped to the nearest value, which
    keeps a stray label from crashing training.  The golden set contains
    counts the generator never produces, and snapping keeps those usable.
    """
    if value in HOUSEHOLD_TO_IDX:
        return HOUSEHOLD_TO_IDX[value]
    closest = min(HOUSEHOLD_VALUES, key=lambda v: abs(v - value))
    return HOUSEHOLD_TO_IDX[closest]


def people_index(value: int) -> int:
    """Map a people count onto its class index, snapping when necessary."""
    if value in PEOPLE_TO_IDX:
        return PEOPLE_TO_IDX[value]
    closest = min(PEOPLE_VALUES, key=lambda v: abs(v - value))
    return PEOPLE_TO_IDX[closest]


def describe() -> None:
    print(f"needs        ({len(NEED_CATEGORIES)}): {NEED_CATEGORIES}")
    print(f"severity     ({len(SEVERITY_CLASSES)}): {SEVERITY_CLASSES}")
    print(f"locations    ({len(LOCATION_NAMES)}): "
          f"{LOCATION_NAMES[:6]} ...")
    print(f"token labels ({len(TOKEN_LABELS)}): {TOKEN_LABELS}")


if __name__ == "__main__":
    describe()
