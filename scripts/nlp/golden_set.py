"""
ReliefNet NLP — Golden Set.

A small, hand-written evaluation set of realistic citizen SMS with labels
assigned by a human reading the message, not by the generator.  It exists to
catch the case where the generator and the model share the same blind spot:
if a generated pattern is systematically wrong, the model can score well on
the synthetic test split and still fail on messages a person wrote.

Each entry records the label a careful reader would assign.  The `notes`
field explains any judgement call.

Run:
    python scripts/nlp/golden_set.py --check
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLDEN_PATH = REPO_ROOT / "data" / "nlp" / "golden_set.jsonl"

# --- Hand-written messages ---------------------------------------------------
# Keys:
#   text     - the raw SMS
#   location - canonical administrative name, or "" when unknown
#   level    - union | upazila | district | division | ""
#   needs    - list from {Food, Water, Medicine, Boat Rescue, Shelter}
#   severity - MODERATE | SEVERE | CRITICAL
#   households / people - as stated or implied by the message
#   trapped  - bool
#   notes    - why these labels
GOLDEN: List[Dict] = [
    {
        "text": "sonagazi school e 20 poribar panibondi, khabar nai",
        "location": "Sonagazi",
        "level": "upazila",
        "needs": ["Food", "Boat Rescue"],
        "severity": "CRITICAL",
        "households": 20,
        "people": 80,
        "trapped": True,
        "notes": "Banglish with romanised place name. Trapped + food shortage -> CRITICAL.",
    },
    {
        "text": "parshuram bazar pani 4 ft eseche, nokua lagbe, 30 family akase",
        "location": "Parshuram",
        "level": "upazila",
        "needs": ["Water", "Boat Rescue"],
        "severity": "CRITICAL",
        "households": 30,
        "people": 120,
        "trapped": False,
        "notes": "Flood depth in feet, boat requested. CRITICAL via Boat Rescue need.",
    },
    {
        "text": "We need food and clean water in Chhagalnaiya for 15 families, please send boat",
        "location": "Chhagalnaiya",
        "level": "upazila",
        "needs": ["Food", "Water", "Boat Rescue"],
        "severity": "CRITICAL",
        "households": 15,
        "people": 60,
        "trapped": False,
        "notes": "Plain English, three needs -> CRITICAL via Boat Rescue.",
    },
    {
        "text": "sonagj school e pani useche, 25 poribar, boat lagbe",
        "location": "Sonagazi",
        "level": "upazila",
        "needs": ["Water", "Boat Rescue"],
        "severity": "CRITICAL",
        "households": 25,
        "people": 100,
        "trapped": False,
        "notes": "Typo 'sonagj' for Sonagazi. This is the case the regex parser fails.",
    },
    {
        "text": "amar gari panibondi, garib family, dhurom lagbe, 12 family",
        "location": "",
        "level": "",
        "needs": ["Boat Rescue"],
        "severity": "CRITICAL",
        "households": 12,
        "people": 48,
        "trapped": True,
        "notes": "No place name. Must NOT be pinned to a default upazila.",
    },
    {
        "text": "আমাদের এলাকায় পানি বাড়ছে। প্রায় ৫০ পরিবার পানিবন্দী। খাবার ও বিশুদ্ধ পানি প্রয়োজন। সোনাগাজী, ফেনী।",
        "location": "Sonagazi",
        "level": "upazila",
        "needs": ["Food", "Water", "Boat Rescue"],
        "severity": "CRITICAL",
        "households": 50,
        "people": 200,
        "trapped": True,
        "notes": "Full Bangla with Bangla numerals. Matches the existing test fixture.",
    },
    {
        "text": "জরুরী সাহায্য দরকার! পরশুরাম বাজারে পানি বুক সমান। ১০ পরিবার ঘরে আটকে আছে, দ্রুত উদ্ধার বোট পাঠান।",
        "location": "Parshuram",
        "level": "upazila",
        "needs": ["Water", "Boat Rescue"],
        "severity": "CRITICAL",
        "households": 10,
        "people": 40,
        "trapped": True,
        "notes": "Matches the existing test fixture.",
    },
    {
        "text": "Daganbhuiyan Ataturk Govt Model High School er pashei pani 3 feet, 60 family, ashroy dorkar",
        "location": "Daganbhuiyan",
        "level": "upazila",
        "needs": ["Shelter", "Water"],
        "severity": "SEVERE",
        "households": 60,
        "people": 240,
        "trapped": False,
        "notes": "Landmark-relative reference resolved through the institution gazetteer.",
    },
    {
        "text": "Feni Sadar te khabar lagbe, 100 family, pani nai",
        "location": "Feni Sadar",
        "level": "upazila",
        "needs": ["Food", "Water"],
        "severity": "SEVERE",
        "households": 100,
        "people": 400,
        "trapped": False,
        "notes": "Two needs -> SEVERE, not CRITICAL.",
    },
    {
        "text": "Char Dorbesh union er Cyclone Shelter e 12 ghar, ghum lagbe, pani lagbe",
        "location": "Char Dorbesh",
        "level": "union",
        "needs": ["Shelter", "Water"],
        "severity": "SEVERE",
        "households": 12,
        "people": 48,
        "trapped": False,
        "notes": "Union-level reference to a cyclone shelter.",
    },
    {
        "text": "খাবার দরকার ৩০ পরিবারের, সোনাগাজী",
        "location": "Sonagazi",
        "level": "upazila",
        "needs": ["Food"],
        "severity": "MODERATE",
        "households": 30,
        "people": 120,
        "trapped": False,
        "notes": "Single need, no escalation -> MODERATE.",
    },
    {
        "text": "osud lagbe, 25 family, chhagalnaiya",
        "location": "Chhagalnaiya",
        "level": "upazila",
        "needs": ["Medicine"],
        "severity": "MODERATE",
        "households": 25,
        "people": 100,
        "trapped": False,
        "notes": "Single need -> MODERATE.",
    },
    {
        "text": "shelter lagbe, 40 family, subarnachar",
        "location": "Subarnachar",
        "level": "upazila",
        "needs": ["Shelter"],
        "severity": "MODERATE",
        "households": 40,
        "people": 160,
        "trapped": False,
        "notes": "Subarnachar comes from the institution file, not the boundary file.",
    },
    {
        "text": "pani boroche, 200 ghar, Gowainghat, boat pathate hobe jaldi",
        "location": "Gowainghat",
        "level": "upazila",
        "needs": ["Water", "Boat Rescue"],
        "severity": "CRITICAL",
        "households": 200,
        "people": 800,
        "trapped": False,
        "notes": "Rapidly rising water + boat -> CRITICAL.",
    },
    {
        "text": "amar bazarer dike pani 3 feet, 15 family, jaldi help lagbe",
        "location": "",
        "level": "",
        "needs": ["Water"],
        "severity": "SEVERE",
        "households": 15,
        "people": 60,
        "trapped": False,
        "notes": "Relative reference with no administrative name; severity from escalation cue.",
    },
    {
        "text": "Senbagh degree college er shamne 8 poribar, medicine dorkar, pani o lagbe",
        "location": "Senbagh",
        "level": "upazila",
        "needs": ["Medicine", "Water"],
        "severity": "SEVERE",
        "households": 8,
        "people": 32,
        "trapped": False,
        "notes": "Landmark reference to Senbagh Degree College.",
    },
]


def write_golden(path: Path = GOLDEN_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for i, row in enumerate(GOLDEN):
            ex = {
                "id": f"golden-{i:03d}",
                "text": row["text"],
                "labels": {
                    "location_canonical": row["location"],
                    "location_level": row["level"],
                    "needs": row["needs"],
                    "severity": row["severity"],
                    "households": row["households"],
                    "people": row["people"],
                    "is_trapped": row["trapped"],
                    "location_confidence": "HIGH" if row["location"] else "LOW",
                },
                "meta": {
                    "source": "handwritten",
                    "notes": row["notes"],
                },
            }
            fh.write(json.dumps(ex, ensure_ascii=False) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="validate the golden set")
    args = ap.parse_args()

    if args.check:
        path = GOLDEN_PATH
        if not path.exists():
            print(f"golden set missing: {path}")
            raise SystemExit(1)
        rows = [json.loads(l) for l in open(path, "r", encoding="utf-8")]
        print(f"golden set: {len(rows)} entries")
        for r in rows:
            lab = r["labels"]
            print(
                f"  {r['id']}  loc={lab['location_canonical'] or '(none)':<18}"
                f" needs={','.join(lab['needs']):<34}"
                f" sev={lab['severity']:<9} hh={lab['households']}"
            )
        return

    write_golden()
    print(f"wrote {len(GOLDEN)} golden examples -> {GOLDEN_PATH}")


if __name__ == "__main__":
    main()
