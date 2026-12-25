"""
ReliefNet NLP — Score readers on labelled messages.

    python -m scripts.nlp.score_sms dev
    python -m scripts.nlp.score_sms test --misses 20
    NLP_ARTIFACTS_DIR=/path/to/other/weights python -m scripts.nlp.score_sms test

"app" is what the running app produces; "rules" is the keyword parser alone.
Do not tune anything on test.
"""

import argparse
import json

from backend.app.core.severity import decide_severity
from backend.app.nlp.places import find_place
from backend.app.nlp.inference import parse_sms_report as app_parse
from backend.app.sms.parser import parse_sms_report as rules_parse
from scripts.nlp.sms_data import NEEDS, load_messages


def truth(row: dict) -> dict:
    needs = set(row["needs"]) | ({"Boat Rescue"} if row.get("trapped") else set())
    severity = decide_severity(needs, trapped=bool(row.get("trapped")), danger=bool(row.get("danger")), ill=bool(row.get("ill")),
                               harm=bool(row.get("flood")))
    place = find_place([row["place"]]) if row.get("place") else None
    return {"place": place and place["canonical"], "needs": needs, "severity": severity,
            "households": row.get("households"), "people": row.get("people")}


def score(name: str, parse, rows: list, misses: int) -> dict:
    n = len(rows)
    right = dict.fromkeys(("place", "needs", "severity", "headcount"), 0)
    per_need = {need: [0, 0, 0] for need in NEEDS}
    invented = missed_critical = critical = 0
    for row in rows:
        want, got = truth(row), parse("", row["text"])
        needs = set(got["need_types"])
        # A message states one count; the other is worked out from it.
        stated = [k for k in ("households", "people") if want[k]]
        ok = {
            "place": got["location"] == want["place"],
            "needs": needs == want["needs"],
            "severity": got["severity"] == want["severity"],
            "headcount": all(got[f"{k}_affected"] == want[k] for k in stated) if stated else not got["households_affected"],
        }
        for k in right:
            right[k] += ok[k]
        for need, c in per_need.items():
            c[0] += need in needs and need in want["needs"]
            c[1] += need in needs and need not in want["needs"]
            c[2] += need not in needs and need in want["needs"]
        invented += bool(needs - want["needs"])
        critical += want["severity"] == "CRITICAL"
        missed_critical += want["severity"] == "CRITICAL" != got["severity"]
        if misses and not all(ok.values()):
            misses -= 1
            wrong = {k: (got[{"place": "location", "needs": "need_types"}.get(k, "severity")] if k != "headcount"
                         else (got["households_affected"], got["people_affected"]), want.get(k) or stated and [want[s] for s in stated])
                     for k in ok if not ok[k]}
            print(f"  {row['text'][:150]}\n      {wrong}")
    out = {**{k: round(v / n, 3) for k, v in right.items()},
           "need_f1": {k: round(2 * c[0] / max(1, 2 * c[0] + c[1] + c[2]), 3) for k, c in per_need.items()},
           "needs_invented": invented, "critical_missed": f"{missed_critical}/{critical}"}
    print(name, json.dumps(out))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name")
    ap.add_argument("--misses", type=int, default=0)
    args = ap.parse_args()
    rows = load_messages(args.name)
    print(f"{args.name}: {len(rows)} messages")
    score("rules", rules_parse, rows, 0)
    score("app  ", app_parse, rows, args.misses)
