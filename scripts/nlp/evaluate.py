"""
ReliefNet NLP — Evaluation Harness.

Scores the learned model against the regex baseline on every split plus the
handwritten golden set.

    python scripts/nlp/evaluate.py

The report covers the three things the SMS triage actually depends on:
the location, the need set, and the severity.  Counts are scored separately
because they are regression outputs with an exact-match threshold that
would otherwise hide a usable estimate behind a single off-by-one.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.nlp.label_space import NEED_CATEGORIES  # noqa: E402

SPLITS_DIR = REPO_ROOT / "data" / "nlp" / "splits"
GOLDEN_PATH = REPO_ROOT / "data" / "nlp" / "golden_set.jsonl"


def load_rows(path: Path) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------
def _normalise_location(name: Optional[str]) -> Optional[str]:
    return name.strip().lower() if name else None


def _severity_match(predicted: Optional[str], expected: Optional[str]) -> bool:
    """SEVERE and CRITICAL are adjacent; treat that as a near miss."""
    if predicted == expected:
        return True
    order = ["MODERATE", "SEVERE", "CRITICAL"]
    if predicted not in order or expected not in order:
        return False
    return abs(order.index(predicted) - order.index(expected)) == 1


def _accuracy(hits: int, n: int) -> float:
    return hits / n if n else 0.0


def score_predictions(
    predictions: List[Dict[str, Any]],
    rows: List[Dict[str, Any]],
    quantity_tolerance: float = 0.0,
) -> Dict[str, Any]:
    """Compute field-level agreement between predictions and gold labels."""
    n = len(rows)
    if n == 0:
        return {"n": 0}

    hits = {"location": 0, "location_exact": 0, "needs": 0, "severity": 0,
            "severity_exact": 0, "trapped": 0, "households": 0, "people": 0}
    # Strict exact-match counters for the quantity fields.  The tolerant
    # "households"/"people" hits above allow a 10% error band, which
    # flatters a model whose counts are close but wrong; a dispatcher
    # sizing a convoy needs the number to be right, not nearly right.
    exact_households = 0
    exact_people = 0
    quantity_stated = 0
    quantity_total = 0
    abs_errors: List[float] = []
    needs_precision_sum = 0.0
    needs_recall_sum = 0.0
    needs_exact = 0
    failures: List[Dict[str, Any]] = []

    for pred, row in zip(predictions, rows):
        gold = row["labels"]
        problems = []

        if _normalise_location(pred.get("location")) == _normalise_location(
            gold.get("location_canonical")
        ):
            hits["location"] += 1
            hits["location_exact"] += 1
        else:
            problems.append("location")

        predicted_needs = set(pred.get("need_types") or [])
        expected_needs = set(gold.get("needs") or [])
        if predicted_needs == expected_needs:
            hits["needs"] += 1
            needs_exact += 1
        else:
            problems.append("needs")
        if expected_needs:
            needs_precision_sum += len(predicted_needs & expected_needs) / len(
                predicted_needs or {1}
            )
            needs_recall_sum += len(predicted_needs & expected_needs) / len(
                expected_needs
            )
        else:
            needs_precision_sum += float(not predicted_needs)
            needs_recall_sum += float(not predicted_needs)

        predicted_severity = pred.get("severity")
        if predicted_severity == gold.get("severity"):
            hits["severity"] += 1
            hits["severity_exact"] += 1
        elif _severity_match(predicted_severity, gold.get("severity")):
            hits["severity"] += 1
        else:
            problems.append("severity")

        if bool(pred.get("is_trapped")) == bool(gold.get("is_trapped")):
            hits["trapped"] += 1
        else:
            problems.append("trapped")

        # The model renders quantities under the parser contract names
        # ("households_affected"), while the regex parser and the gold
        # labels use the short form.  Accept either so both sources are
        # scored on the same field rather than silently counting a
        # missing key as "no count stated".
        resolved = {}
        for key in ("households", "people"):
            got = pred.get(key)
            if got is None:
                alt = {
                    "households": "households_affected",
                    "people": "people_affected",
                }[key]
                got = pred.get(alt)
            resolved[key] = got

        for key in ("households", "people"):
            expected = gold.get(key)
            got = resolved[key]
            if expected is None:
                # Nothing was stated; predicting nothing is the only correct
                # behaviour, but we do not penalise a derived estimate here
                # because the corpus derives one of the pair from the other.
                hits[key] += 1
                continue
            if got is None:
                problems.append(key)
                quantity_total += 1
                continue
            quantity_total += 1
            if got == expected:
                if key == "households":
                    exact_households += 1
                else:
                    exact_people += 1
                if key == "households":
                    abs_errors.append(0.0)
            else:
                if key == "households":
                    abs_errors.append(abs(got - expected))
            tolerance = max(quantity_tolerance, expected * 0.1)
            if abs(got - expected) <= tolerance:
                hits[key] += 1
            else:
                problems.append(key)

        if gold.get("households") is not None:
            quantity_stated += 1

        if problems:
            failures.append({
                "id": row.get("id"),
                "text": row.get("text"),
                "problems": problems,
                "predicted": {
                    "location": pred.get("location"),
                    "needs": sorted(predicted_needs),
                    "severity": predicted_severity,
                    "households": resolved["households"],
                    "people": resolved["people"],
                    "is_trapped": pred.get("is_trapped"),
                },
                "expected": {
                    "location": gold.get("location_canonical"),
                    "needs": sorted(expected_needs),
                    "severity": gold.get("severity"),
                    "households": gold.get("households"),
                    "people": gold.get("people"),
                    "is_trapped": gold.get("is_trapped"),
                },
            })

    return {
        "n": n,
        "location": _accuracy(hits["location"], n),
        "location_exact": _accuracy(hits["location_exact"], n),
        "needs_exact": needs_exact / n,
        "needs_precision": needs_precision_sum / n,
        "needs_recall": needs_recall_sum / n,
        "severity": _accuracy(hits["severity"], n),
        "severity_exact": _accuracy(hits["severity_exact"], n),
        "trapped": _accuracy(hits["trapped"], n),
        "households": _accuracy(hits["households"], n),
        "people": _accuracy(hits["people"], n),
        # Strict exact-match rates over the examples that stated a count.
        "households_exact": (
            exact_households / quantity_stated if quantity_stated else 0.0
        ),
        "people_exact": (
            exact_people / quantity_stated if quantity_stated else 0.0
        ),
        "households_mae": (
            sum(abs_errors) / len(abs_errors) if abs_errors else 0.0
        ),
        "quantity_stated": quantity_stated,
        "failures": failures,
    }


# ---------------------------------------------------------------------------
# Predictors
# ---------------------------------------------------------------------------
def regex_predictions(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from backend.app.sms.parser import parse_sms_report

    return [
        parse_sms_report(sender="+8801700000000", raw_message=row["text"])
        for row in rows
    ]


def model_predictions(rows: List[Dict[str, Any]]) -> Optional[List[Dict[str, Any]]]:
    from backend.app.nlp.inference import get_engine

    engine = get_engine()
    if not engine.available:
        print(f"model unavailable: {engine.unavailable_reason}")
        return None
    return [
        engine.predict(row["text"]).to_parser_contract(
            sender="+8801700000000", raw_message=row["text"]
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(REPO_ROOT / "data" / "nlp" / "eval_report.json"))
    ap.add_argument("--show-failures", type=int, default=0,
                    help="print N failing examples per split")
    args = ap.parse_args()

    sources: Dict[str, List[Dict[str, Any]]] = {}
    for name in ("train", "validation", "test", "hard_test"):
        path = SPLITS_DIR / f"{name}.jsonl"
        if path.exists():
            sources[name] = load_rows(path)
    if GOLDEN_PATH.exists():
        sources["golden"] = load_rows(GOLDEN_PATH)

    report: Dict[str, Any] = {"splits": {}, "need_categories": NEED_CATEGORIES}

    for name, rows in sources.items():
        print(f"\n=== {name} (n={len(rows)}) ===")
        entry: Dict[str, Any] = {}

        regex_preds = regex_predictions(rows)
        entry["regex"] = score_predictions(regex_preds, rows)
        print(
            f"  regex   loc={entry['regex']['location']:.3f} "
            f"needs={entry['regex']['needs_exact']:.3f} "
            f"sev={entry['regex']['severity']:.3f} "
            f"trapped={entry['regex']['trapped']:.3f}"
        )

        model_preds = model_predictions(rows)
        if model_preds is not None:
            entry["model"] = score_predictions(model_preds, rows)
            print(
                f"  model   loc={entry['model']['location']:.3f} "
                f"needs={entry['model']['needs_exact']:.3f} "
                f"sev={entry['model']['severity']:.3f} "
                f"trapped={entry['model']['trapped']:.3f}"
            )

        report["splits"][name] = entry

        if args.show_failures:
            for source in ("model", "regex"):
                if source not in entry:
                    continue
                for failure in entry[source]["failures"][: args.show_failures]:
                    print(f"\n  [{source}] {failure['id']}: {failure['text'][:110]}")
                    print(f"      problems: {failure['problems']}")
                    print(f"      predicted: {failure['predicted']}")
                    print(f"      expected:  {failure['expected']}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"\nreport written to {out_path}")


if __name__ == "__main__":
    main()
