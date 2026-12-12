"""
ReliefNet NLP — Dataset Splitter.

Splits the generated corpus into train / validation / test partitions.

Split strategy
--------------
Splits are made *stratified* on (severity, location_level, has_location)
so that every partition has the same label distribution, and the test set
is a fair estimate of generalisation.

In addition, the corpus contains a deliberately hard subset (messages
where typos and code-switching were injected).  The splitter carves out a
separate "hard" test partition from that subset, so that robustness to
noisy input can be measured independently of clean-input accuracy.  The
hard test examples are excluded from train and validation entirely, which
means a model cannot score well on the hard slice by memorising it.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = REPO_ROOT / "data" / "nlp" / "banglish_sms_dataset.jsonl"
DEFAULT_OUTDIR = REPO_ROOT / "data" / "nlp" / "splits"


def stratify_key(ex: Dict) -> Tuple:
    lab = ex["labels"]
    return (
        lab["severity"],
        lab["location_level"] or "none",
        "loc" if lab["location_canonical"] else "noloc",
        len(lab["needs"]),
    )


def split(
    examples: List[Dict],
    seed: int,
    train_frac: float = 0.80,
    val_frac: float = 0.10,
    hard_test_frac: float = 0.25,
) -> Dict[str, List[Dict]]:
    """
    Split into train / val / test / hard_test.

    hard_test_frac is the fraction of the *hard* subset reserved as a
    dedicated robustness test set.
    """
    rng = random.Random(seed)

    hard = [e for e in examples if e["meta"].get("is_hard")]
    easy = [e for e in examples if not e["meta"].get("is_hard")]

    # Reserve the hard robustness slice first, and remove it from the pool
    # so it cannot leak into train or validation.
    rng.shuffle(hard)
    n_hard_test = int(len(hard) * hard_test_frac)
    hard_test = hard[:n_hard_test]
    hard_rest = hard[n_hard_test:]

    # Stratified split of the remaining examples.
    buckets: Dict[Tuple, List[Dict]] = defaultdict(list)
    for ex in easy + hard_rest:
        buckets[stratify_key(ex)].append(ex)

    train: List[Dict] = []
    val: List[Dict] = []
    test: List[Dict] = []

    for key in sorted(buckets):
        group = buckets[key]
        rng.shuffle(group)
        n = len(group)
        n_train = int(n * train_frac)
        n_val = int(n * val_frac)
        train.extend(group[:n_train])
        val.extend(group[n_train:n_train + n_val])
        test.extend(group[n_train + n_val:])

    for bucket in (train, val, test, hard_test):
        bucket.sort(key=lambda e: e["id"])

    return {
        "train": train,
        "validation": val,
        "test": test,
        "hard_test": hard_test,
    }


def write_split(rows: List[Dict], path: Path) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for ex in rows:
            fh.write(json.dumps(ex, ensure_ascii=False) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset", default=str(DEFAULT_DATASET))
    ap.add_argument("--outdir", default=str(DEFAULT_OUTDIR))
    ap.add_argument("--seed", type=int, default=20260226)
    args = ap.parse_args()

    with open(args.dataset, "r", encoding="utf-8") as fh:
        examples = [json.loads(line) for line in fh]

    parts = split(examples, args.seed)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    for name, rows in parts.items():
        write_split(rows, outdir / f"{name}.jsonl")
        print(f"{name:<11} {len(rows):>6}")

    total = sum(len(v) for v in parts.values())
    print(f"{'total':<11} {total:>6}  (dataset {len(examples)})")

    # Verify no id leakage between partitions.
    ids = {name: {e["id"] for e in rows} for name, rows in parts.items()}
    names = list(ids)
    leaks = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            overlap = ids[a] & ids[b]
            if overlap:
                leaks.append((a, b, len(overlap)))
    if leaks:
        print("LEAKAGE DETECTED:", leaks)
        raise SystemExit(1)
    print("no id leakage between partitions: OK")

    # Report label balance per partition.
    from collections import Counter
    print()
    for name, rows in parts.items():
        sev = Counter(e["labels"]["severity"] for e in rows)
        n_loc = sum(1 for e in rows if e["labels"]["location_canonical"])
        hard = sum(1 for e in rows if e["meta"].get("is_hard"))
        print(
            f"{name:<11} sev={dict(sev)} "
            f"with_loc={n_loc}/{len(rows)} hard={hard}"
        )


if __name__ == "__main__":
    main()
