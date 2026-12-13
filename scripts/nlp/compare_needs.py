"""Show, on concrete corpus examples, where the model and the regex parser
disagree on needs — and what each costs.

The model is much stronger at locating a place but weaker at recovering every
need a message implies.  For a relief platform that matters in opposite
directions: a missed location strands a report, but a missed need means a
family that asked for food and a boat only gets one of them.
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


def main() -> None:
    engine = get_engine()
    rows = [
        json.loads(line)
        for line in open(REPO_ROOT / "data" / "nlp" / "splits" / "test.jsonl", encoding="utf-8")
    ]

    model_missed_need = 0
    regex_missed_need = 0
    both = 0
    shown = 0

    for row in rows:
        want = set(row["labels"]["needs"])
        if not want:
            continue

        model_needs = set(
            engine.predict(row["text"]).to_parser_contract("+8801700000000", row["text"])
            .get("need_types") or []
        )
        regex_needs = set(
            regex_parse(sender="+8801700000000", raw_message=row["text"]).get("need_types") or []
        )

        model_lost = want - model_needs
        regex_lost = want - regex_needs

        if model_lost:
            model_missed_need += 1
        if regex_lost:
            regex_missed_need += 1
        if model_lost and regex_lost:
            both += 1

        if model_lost and shown < 8:
            shown += 1
            print(f"MSG: {row['text'][:78]}")
            print(f"  truth      : {sorted(want)}")
            print(f"  model got  : {sorted(model_needs)}   (missed {sorted(model_lost)})")
            print(f"  regex got  : {sorted(regex_needs)}")
            print()

    n = len(rows)
    print(f"messages where a need is missed  ->  model: {model_missed_need}/{n}"
          f"   regex: {regex_missed_need}/{n}")
    print(f"messages where BOTH miss a need   ->  {both}/{n}")


if __name__ == "__main__":
    main()
