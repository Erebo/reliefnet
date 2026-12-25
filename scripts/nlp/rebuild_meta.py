"""Reconstruct model_meta.json from the label space for an existing checkpoint.

The training script writes the metadata sidecar only after the final epoch.
If a run is interrupted, the checkpoint is valid but the engine refuses to
load it because _check_artifacts() requires both files.  This rebuilds the
sidecar from the same sources train.py uses, so a completed checkpoint is
usable without a full retrain.
"""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.nlp.label_space import (  # noqa: E402
    HOUSEHOLD_SCALE,
    HOUSEHOLD_VALUES,
    LOCATION_NAMES,
    NEED_CATEGORIES,
    PEOPLE_SCALE,
    PEOPLE_VALUES,
    SEVERITY_CLASSES,
    TOKEN_LABELS,
)

ARTIFACTS_DIR = REPO_ROOT / "backend" / "app" / "nlp" / "artifacts"


def main() -> None:
    raise SystemExit("This was for the first model. The app now uses the one from scripts/nlp/train_sms.py.")
    state_path = ARTIFACTS_DIR / "model_state.pt"
    if not state_path.exists():
        print(f"no checkpoint at {state_path}", file=sys.stderr)
        raise SystemExit(1)

    meta = {
        "base_model": "csebuetnlp/banglabert",
        "max_length": 96,
        "needs": NEED_CATEGORIES,
        "severity": SEVERITY_CLASSES,
        "token_labels": TOKEN_LABELS,
        "locations": LOCATION_NAMES,
        "household_scale": HOUSEHOLD_SCALE,
        "people_scale": PEOPLE_SCALE,
        "household_values": HOUSEHOLD_VALUES,
        "people_values": PEOPLE_VALUES,
        "quantity_head": "classification",
        "reconstructed": True,
    }

    out_path = ARTIFACTS_DIR / "model_meta.json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)

    print(f"wrote {out_path}")
    print(f"  needs       : {len(NEED_CATEGORIES)}")
    print(f"  severity    : {len(SEVERITY_CLASSES)}")
    print(f"  locations   : {len(LOCATION_NAMES)}")
    print(f"  token labels: {len(TOKEN_LABELS)}")


if __name__ == "__main__":
    main()
