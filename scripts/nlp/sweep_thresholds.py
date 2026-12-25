"""Sweep the needs decode thresholds to see how much of the recall gap is
thresholding rather than model capability.

The model scores each need independently; _decode_needs accepts a need when
its probability clears NEEDS_THRESHOLD, or when it is the top-ranked need and
clears NEEDS_RELATIVE_THRESHOLD.  A high absolute floor therefore discards
genuine secondary needs.
"""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.nlp.inference import SmsNluEngine  # noqa: E402
from scripts.nlp.label_space import NEED_CATEGORIES  # noqa: E402


def decode(probs, abs_floor, rel_floor):
    scores = list(probs)
    if not scores:
        return []
    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    accepted = {i for i, s in enumerate(scores) if s >= abs_floor}
    top = ranked[0]
    if scores[top] >= rel_floor:
        accepted.add(top)
    return [NEED_CATEGORIES[i] for i in sorted(accepted)]


def main() -> None:
    raise SystemExit("This was for the first model. The app now uses the one from scripts/nlp/train_sms.py.")
    engine = SmsNluEngine()
    rows = [
        json.loads(line)
        for line in open(REPO_ROOT / "data" / "nlp" / "splits" / "test.jsonl", encoding="utf-8")
    ]
    # The tokenizer and weights load lazily on the first prediction.
    engine.predict(rows[0]["text"])

    # Collect raw needs probabilities once, then re-decode at each threshold.
    import torch

    cached = []
    for row in rows:
        from scripts.nlp.label_space import (  # noqa: E402
            CONFIDENCE_TO_IDX,
            LOCATION_TO_IDX,
            PEOPLE_SCALE,
            SEVERITY_TO_IDX,
            TOKEN_LABEL_TO_IDX,
        )
        enc = engine._tokenizer(
            row["text"], truncation=True, max_length=96,
            return_offsets_mapping=True, return_tensors=None,
        )
        enc.pop("offset_mapping")
        input_ids = torch.tensor([enc["input_ids"]], dtype=torch.long)
        attention_mask = torch.tensor([enc["attention_mask"]], dtype=torch.long)
        out = engine._model(input_ids, attention_mask)
        probs = torch.softmax(out.needs_logits, dim=-1)[0].tolist()
        cached.append((row["labels"], probs))

    print(f"{'abs':>6}{'rel':>6}{'exact':>9}{'prec':>8}{'recall':>9}{'n_need':>9}")
    print("-" * 47)
    for abs_floor, rel_floor in [
        (0.30, 0.20),   # current production setting
        (0.25, 0.15),
        (0.20, 0.10),
        (0.15, 0.08),
        (0.10, 0.05),
        (0.05, 0.02),
    ]:
        exact = tp = fp = fn = 0
        n_pred = 0
        for labels, probs in cached:
            got = set(decode(probs, abs_floor, rel_floor))
            want = set(labels["needs"])
            exact += got == want
            tp += len(got & want)
            fp += len(got - want)
            fn += len(want - got)
            n_pred += len(got)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        n = len(cached)
        print(
            f"{abs_floor:>6.2f}{rel_floor:>6.2f}{exact / n:>9.3f}"
            f"{prec:>8.3f}{rec:>9.3f}{n_pred / n:>9.2f}"
        )


if __name__ == "__main__":
    main()
