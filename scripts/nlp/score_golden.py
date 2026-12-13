"""Measure model accuracy on the golden set with console-safe encoding."""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.nlp.inference import SmsNluEngine  # noqa: E402


def main() -> None:
    engine = SmsNluEngine()
    rows = [
        json.loads(line)
        for line in open(REPO_ROOT / "data" / "nlp" / "golden_set.jsonl", encoding="utf-8")
    ]

    loc_ok = need_exact = need_recall = sev_ok = hh_ok = trapped_ok = 0
    hh_err = 0

    for row in rows:
        exp = row["labels"]
        pred = engine.predict(row["text"]).to_parser_contract("+8801700000000", row["text"])

        l_ok = pred.get("location") == exp["location_canonical"]
        got_needs = set(pred.get("need_types") or [])
        want_needs = set(exp["needs"])
        n_ok = got_needs == want_needs
        s_ok = pred.get("severity") == exp["severity"]
        h_ok = pred.get("households_affected") == exp["households"]
        t_ok = bool(pred.get("is_trapped")) == bool(exp["is_trapped"])

        loc_ok += l_ok
        need_exact += n_ok
        need_recall += len(got_needs & want_needs)
        sev_ok += s_ok
        hh_ok += h_ok
        trapped_ok += t_ok
        hh_err += abs((pred.get("households_affected") or 0) - (exp["households"] or 0))

        if not (l_ok and n_ok and s_ok):
            print(f"MISS | {row['text'][:62]}")
            if not l_ok:
                print(f"      loc   got={pred.get('location')!r} want={exp['location_canonical']!r}")
            if not n_ok:
                print(f"      needs got={sorted(got_needs)} want={sorted(want_needs)}")
            if not s_ok:
                print(f"      sev   got={pred.get('severity')} want={exp['severity']}")

    n = len(rows)
    total_want_needs = sum(len(set(r["labels"]["needs"])) for r in rows)
    print()
    print(f"GOLDEN SET (n={n})")
    print(f"  location exact   : {loc_ok}/{n}  ({loc_ok / n:.1%})")
    print(f"  needs exact      : {need_exact}/{n}  ({need_exact / n:.1%})")
    print(f"  need recall      : {need_recall}/{total_want_needs}  ({need_recall / total_want_needs:.1%})")
    print(f"  severity exact   : {sev_ok}/{n}  ({sev_ok / n:.1%})")
    print(f"  households exact : {hh_ok}/{n}  ({hh_ok / n:.1%})  MAE={hh_err / n:.2f}")
    print(f"  trapped exact    : {trapped_ok}/{n}  ({trapped_ok / n:.1%})")


if __name__ == "__main__":
    main()
