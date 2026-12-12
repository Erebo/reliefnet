# ReliefNet Banglish/Bangla Distress SMS Dataset

**Version:** 1.0
**Generator:** `scripts/nlp/build_dataset.py` (seed `20260226`)
**Validator:** `scripts/nlp/validate_dataset.py`
**Splitter:** `scripts/nlp/split_dataset.py`
**Size:** 6,000 labelled examples

---

## 1. Purpose

This corpus trains the ReliefNet SMS NLU model that replaces the deterministic
regex parser in `backend/app/sms/parser.py`. It targets the failure modes that
parser exhibits on real-world citizen SMS:

| Failure in the current regex parser | What this corpus provides |
| :--- | :--- |
| Alias dictionary fails on typos (`sonagj`, `feni sdar`, `Munshiirhat`) | Location mentions with systematic single-character corruption |
| Unknown location silently defaults to `Sonagazi` with Feni coordinates | 14% of examples have **no** location, labelled as such, so the model learns to abstain |
| Severity not derived from needs — `panibondi` messages score MODERATE | Severity is a strict function of needs + trapped state, always textually grounded |
| No handling of code-switched Banglish | ~96% of messages are code-switched across Bangla / Banglish / English |
| Only 10 hard-coded upazilas in the alias list | 97 canonical locations across 4 administrative levels, 353 surface forms |
| No relative-reference handling (`amar bazarer dike`) | Landmark and deictic reference frames |
| Household extraction depends on an exact `\d+\s*(পরিবার|family)` match | Quantity expressions with Bangla numerals, corrupted markers, and people-vs-household distinction |

---

## 2. Data sources

Every label in this corpus traces back to a file already in the repository.
No external scraping was performed.

| Source file | Used for | Records |
| :--- | :--- | :--- |
| `data/boundaries/bangladesh_admin.json` | Canonical division / district / upazila / union names, Bangla names, `pcode`, centroids, population estimates | 8 divisions, 8 districts, 10 upazilas, 6 unions |
| `data/institutions/bangladesh_institutions.json` | Landmark anchors (BANBEIS / OSM) and the additional upazilas/unions they imply | 43 institutions |

**Derived:** 14 upazilas and 24 unions in total (the institution file implies
`Subarnachar`, `Gowainghat`, `Jaintapur`, `Musapur`, `Char Elahi`, `Basurhat`,
`Alirgaon`, `Bholaganj`, `Nijpat`, `Kabirhat`, `Munshirhat`, `Feni Pourashava`
and others absent from the boundary file).

**Surface forms:** 353 aliases across 97 canonical locations. Each alias is
tagged with its provenance:

| Provenance tag | Meaning | Count |
| :--- | :--- | ---: |
| `canonical:data/boundaries` | Literally present in the boundary JSON | 64 |
| `canonical:data/institutions` | Literally present in the institution JSON | 86 |
| `derived:data/institutions` | Implied by an institution's `upazila`/`union` field | 22 |
| `mechanical:variant` | Generated romanisation variants (v↔b, ch↔c, vowel drift, syllable spacing) | 91 |
| `handbook:colloquial` | Hand-curated colloquial spellings (`sonagaji`, `feni sdar`, `chagalnaiya`) | 67 |
| `handbook:bangla` | Bangla-script spellings and common transliterations | 23 |

---

## 3. Generation method

A template + slot-filling pipeline with controlled linguistic perturbation.

1. **Location selection** — drawn from the gazetteer, weighted toward union and
   upazila level (the levels citizens actually name). In 22% of cases the
   location is expressed as a **landmark reference** (`college er pase`,
   `school er front`, `বাজারের পাশে`) and resolved through the institution
   gazetteer. In 14% of cases **no** location is present at all.
2. **Need selection** — 1–4 categories from {Food, Water, Medicine, Boat
   Rescue, Shelter}, weighted toward 1–2 because real 2G SMS rarely lists four
   shortages at once.
3. **Surface rendering** — each need is rendered in Bangla, Banglish or
   English from the taxonomy, then wrapped in a natural request frame
   (`lagbe`, `dorkar`, `chai`, `প্রয়োজন`).
4. **Quantity rendering** — households *or* people, in Bangla or Arabic
   numerals. The label records what the text actually states; the counterpart
   is derived (households × 4).
5. **Severity derivation** — a pure function of (needs, trapped):
   - `CRITICAL` — trapped, or a Boat Rescue need
   - `SEVERE` — two or more simultaneous needs
   - `MODERATE` — a single-need request
6. **Composition** — opener + location + need clauses + quantity + depth +
   severity cue + filler.
7. **Corruption** (25% of examples form the *hard* slice):
   - `typo:drop` — character deletion
   - `typo:swap` — adjacent transposition
   - `typo:duplicate` — character doubling
   - `typo:qwerty` — keyboard-adjacent substitution
   - `typo:benglish` — Banglish orthographic confusion (v↔b, sh↔s, ch↔c)

**Label integrity.** Labels are produced by the generation plan, never
re-derived from the rendered text. Label-bearing tokens are protected from
destructive corruption, so every example is textually self-consistent. The
validator re-derives each label independently and confirms this.

---

## 4. Label schema

```json
{
  "id": "reliefnet-sms-000123",
  "text": "SOS. Sonagazi Sadar. khabar lagbe, 50 poribar, panibondi",
  "labels": {
    "location_canonical": "Sonagazi Sadar",
    "location_level": "union",
    "location_context": "Sonagazi Sadar, Sonagazi",
    "division": "Chittagong",
    "district": "Feni",
    "upazila": "Sonagazi",
    "union": "Sonagazi Sadar",
    "lat": 22.852,
    "lon": 91.392,
    "needs": ["Food", "Boat Rescue"],
    "severity": "CRITICAL",
    "households": 50,
    "people": 200,
    "is_trapped": true,
    "location_confidence": "HIGH"
  },
  "meta": {
    "phenomena": ["script:code_switched", "typo:drop"],
    "is_hard": true,
    "location_surface_form": "Sonagazi Sadar",
    "need_surface_forms": {"Food": "khabar", "Boat Rescue": "panibondi"},
    "protected_tokens": ["khabar", "panibondi"]
  }
}
```

`labels.location_canonical` is `""` when the message carries no location.
`labels.needs` uses the same five-category vocabulary as
`backend/app/schemas/sms.py` → `SMSParseResult.need_types`, so a trained model
drops straight into the production contract.

---

## 5. Splits

| Partition | Size | Purpose |
| :--- | ---: | :--- |
| `train` | 4,503 | Model fitting |
| `validation` | 545 | Early stopping, hyper-parameter selection |
| `test` | 599 | Generalisation estimate |
| `hard_test` | 353 | Robustness to typos / code-switching |

Splits are **stratified** on (severity, location level, has-location, need
count) so label distributions match across partitions. The `hard_test` slice is
drawn from the corrupted subset and **excluded from train and validation
entirely**, so a model cannot score well on it by memorisation.

Files: `data/nlp/splits/{train,validation,test,hard_test}.jsonl`

### Golden set

`data/nlp/golden_set.jsonl` holds **16 hand-written** messages with labels
assigned by reading the message, not by the generator. It exists to catch the
case where the generator and the model share a blind spot: a model can score
well on the synthetic test split and still fail on messages a person wrote.

The set deliberately covers the parser's known failure modes — a misspelled
location (`sonagj`), a message with no resolvable location, Bangla numerals,
a landmark-relative reference, and single-need versus multi-need severity.

Regenerate with `python scripts/nlp/golden_set.py`; the labels live in
`scripts/nlp/golden_set.py` as readable Python data.

---

## 6. Validation results

Measured on the full 6,000-example corpus by
`scripts/nlp/validate_dataset.py`, which re-derives every label from the text
using an independent implementation:

| Label | Agreement | Unmatched |
| :--- | ---: | ---: |
| Location | 98.1% | 116 |
| Needs | 97.7% | 138 |
| Severity | 97.2% | 169 |
| Households | 100% | 0 |
| People | 100% | 0 |
| Trapped | 99.9% | 6 |

The residual unmatched cases are **deliberately hard** — multi-character
typos (`dochtor`, `ashrroy`, `Munshiirhat`) that a subword tokeniser can
still learn but a string matcher cannot. They are the point of the hard
slice.

---

## 7. Label distributions

**Severity:** CRITICAL 2,135 (35.6%) · SEVERE 1,656 (27.6%) · MODERATE 2,209 (36.8%)

**Needs** (multi-label, total 10,514): Boat Rescue 2,135 · Shelter 2,097 ·
Water 2,096 · Medicine 2,094 · Food 2,092

**Location level:** union 2,340 · upazila 2,003 · district 565 · division 224 ·
no location 868

**Script mix:** code-switched 5,692 · dominant-Latin 3,436 · dominant-Bangla 2,256 ·
Banglish 182 · pure English 43 · Bangla-numerals 118

**Phenomena:** typo:benglish 545 · typo:duplicate 490 · typo:qwerty 283 ·
typo:swap 175 · typo:drop 172

**Hard slice:** 1,415 (23.6%) · **No-location examples:** 868 (14.5%)

---

## 8. Limitations

1. **Synthetic.** Every message is generated from templates. The corpus
   covers the linguistic phenomena we designed for; it does not contain
   idiosyncratic human phrasing, regional vocabulary from outside the three
   covered districts, or genuine SMS typos we did not model. A model trained
   only on this data will be evaluated against a distribution that is
   plausible but not authentic.
2. **Coverage.** 97 locations across 8 divisions — the institution and
   boundary files cover a small fraction of Bangladesh's ~495 upazilas.
   Locations outside this set will be out-of-distribution.
3. **Severity is synthetic by construction.** The severity label is derived
   from the needs, so the model learns the generator's severity policy
   rather than any external humanitarian triage standard. If that policy is
   wrong, the model reproduces the error faithfully.
4. **No speech channel.** Voice transcripts are not represented.
5. **No adversarial / spam examples.** The corpus contains only genuine
   distress messages, so it cannot train a model to reject non-distress
   traffic (spam, marketing, robocalls) — that needs a separate negative set.

---

## 9. Provenance and licensing

All administrative names, coordinates and institutional anchors originate from
files already committed to this repository, which the project credits to:

- **BANBEIS** (Bangladesh Bureau of Educational Information and Statistics) —
  institutional shelter geometries
- **Survey of Bangladesh (SoB)** and **OpenStreetMap contributors** —
  boundary and anchor data

The generated messages themselves are synthetic compositions produced by
`scripts/nlp/build_dataset.py` and carry no personal data. Sender identifiers
are synthetic placeholders. No real citizen message, phone number, or
personally identifying information was collected or used.

---

## 10. Reproduction

```bash
# Regenerate the corpus (deterministic for a given seed)
python scripts/nlp/build_dataset.py --n 6000 --seed 20260226

# Verify label/text consistency
python scripts/nlp/validate_dataset.py

# Rebuild the partitions
python scripts/nlp/split_dataset.py
```

All three commands are deterministic. Changing the seed changes the corpus;
changing the `--n` value changes its size.
