"""Measure a union strategy: model location + union of model and regex needs.

The model is much stronger at locating a place but weaker at recovering every
need a message implies.  The regex parser is the reverse.  This measures
whether combining them beats either alone, so the shipping configuration can
be chosen on evidence rather than assumption.
"""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.nlp.inference import get_engine  # noqa: E402
from backend.app.sms.parser import parse_sms_report as regex_parse  # noqa: E402


def score(name, loc_hits, need_exact, need_tp, need_fp, need_fn, n, sev_hits):
    prec = need_tp / (need_tp + need_fp) if need_tp + need_fp else 0.0
    rec = need_tp / (need_tp + need_fn) if need_tp + need_fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    print(f"  {name:<26} loc={loc_hits / n:.3f}  sev={sev_hits / n:.3f}  "
          f"needs_exact={need_exact / n:.3f}  prec={prec:.3f} rec={rec:.3f} f1={f1:.3f}")


def main() -> None:
    engine = get_engine()
    for split in ("test", "hard_test", "golden"):
        path = (REPO_ROOT / "data" / "nlp" / "splits" / f"{split}.jsonl")
        if not path.exists():
            path = REPO_ROOT / "data" / "nlp" / "golden_set.jsonl"
        rows = [json.loads(line) for line in open(path, encoding="utf-8")]
        n = len(rows)

        stats = {
            "model_only": [0, 0, 0, 0, 0, 0],
            "regex_only": [0, 0, 0, 0, 0, 0],
            "union": [0, 0, 0, 0, 0, 0],
        }

        for row in rows:
            want_loc = row["labels"]["location_canonical"]
            want_needs = set(row["labels"]["needs"])
            want_sev = row["labels"]["severity"]

            model = engine.predict(row["text"]).to_parser_contract("+8801700000000", row["text"])
            regex = regex_parse(sender="+8801700000000", raw_message=row["text"])

            for key, res, loc in (
                ("model_only", model, model.get("location")),
                ("regex_only", regex, regex.get("location")),
                ("union", model, model.get("location")),
            ):
                s = stats[key]
                if loc == want_loc:
                    s[0] += 1
                if res.get("severity") == want_sev:
                    s[5] += 1

            got_needs = {
                "model_only": set(model.get("need_types") or []),
                "regex_only": set(regex.get("need_types") or []),
                "union": set(model.get("need_types") or []) | set(regex.get("need_types") or []),
            }
            for key, got in got_needs.items():
                s = stats[key]
                s[1] += got == want_needs
                s[2] += len(got & want_needs)
                s[3] += len(got - want_needs)
                s[4] += len(want_needs - got)

        print(f"== {split} (n={n}) ==")
        for key, s in stats.items():
            score(key, s[0], s[1], s[2], s[3], s[4], n, s[5])
        print()


if __name__ == "__main__":
    main()
