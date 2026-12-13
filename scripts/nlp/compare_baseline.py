"""Compare the model against the regex baseline on every scored metric."""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    report = json.loads(
        (REPO_ROOT / "data" / "nlp" / "eval_report.json").read_text(encoding="utf-8")
    )

    for name in ("test", "hard_test", "golden"):
        split = report["splits"].get(name)
        if not split:
            continue
        model = split.get("model", {})
        regex = split.get("regex", {})
        n = model.get("n", 0)

        print(f"== {name} (n={n}) ==")
        print(f"  location   model={model['location']:.3f}  regex={regex['location']:.3f}")
        print(f"  severity   model={model['severity']:.3f}  regex={regex['severity']:.3f}")
        print(f"  trapped    model={model['trapped']:.3f}  regex={regex['trapped']:.3f}")
        print(
            f"  needs      model exact={model['needs_exact']:.3f} "
            f"prec={model['needs_precision']:.3f} rec={model['needs_recall']:.3f}"
        )
        print(
            f"            regex exact={regex['needs_exact']:.3f} "
            f"prec={regex['needs_precision']:.3f} rec={regex['needs_recall']:.3f}"
        )
        print()


if __name__ == "__main__":
    main()
