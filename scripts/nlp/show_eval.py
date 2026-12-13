"""Print the evaluation report as a compact comparison table."""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    path = REPO_ROOT / "data" / "nlp" / "eval_report.json"
    report = json.loads(path.read_text(encoding="utf-8"))

    header = (
        f"{'split':<12}{'n':>6}  {'source':<7}{'loc':>7}{'needs':>8}"
        f"{'sev':>7}{'trap':>7}{'hh_ex':>8}{'ppl_ex':>8}{'hh_mae':>9}"
    )
    print(header)
    print("-" * len(header))

    for name in ("train", "validation", "test", "hard_test", "golden"):
        split = report["splits"].get(name)
        if not split:
            continue
        for src in ("model", "regex"):
            p = split.get(src)
            if not p:
                continue
            mae = p.get("households_mae")
            mae_txt = f"{mae:.2f}" if isinstance(mae, (int, float)) else "-"
            hh_ex = p.get("households_exact")
            hh_txt = f"{hh_ex:.3f}" if isinstance(hh_ex, (int, float)) else "-"
            ppl_ex = p.get("people_exact")
            ppl_txt = f"{ppl_ex:.3f}" if isinstance(ppl_ex, (int, float)) else "-"
            print(
                f"{name:<12}{p.get('n', 0):>6}  {src:<7}"
                f"{p['location']:>7.3f}{p['needs_exact']:>8.3f}"
                f"{p['severity']:>7.3f}{p['trapped']:>7.3f}"
                f"{hh_txt:>8}{ppl_txt:>8}{mae_txt:>9}"
            )
        print()

    print(
        "hh_ex / ppl_ex = strict exact match over examples that stated a count."
    )
    print("hh_mae = mean absolute error of the household count.")


if __name__ == "__main__":
    main()
