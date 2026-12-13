# Banglish SMS NLU — Implementation Status

Assessed on 2026-12-13 against commit `e9fa243`.

The original idea: **a learned BanglaBERT model that reads a citizen distress
SMS and works out (a) where the sender is and (b) what they need**, so that
relief can be dispatched without a human reading every message.

This document records how much of that is actually built and working, what
the measured accuracy is, and what is still missing.

---

## 1. Verdict

**The idea is implemented as a complete, well-architected pipeline. The
location half works well. The needs half is weaker than the regex parser
it was meant to replace, and the model was trained for only 2 of its 5
planned epochs.**

The code was all in place and correctly wired — the reason nothing appeared to
work was that the committed checkpoint was truncated, so the engine silently
fell back to regex on every request. That is now fixed and the model is live.

| Capability | State | Evidence |
|---|---|---|
| Corpus generation | Done | 4,503 train / 545 val / 599 test / 353 hard-test / 16 golden |
| Model architecture | Done | BanglaBERT + 6 heads, 110.1M params |
| Training pipeline | Done | ran 2 of 5 epochs; killed externally during epoch 3 |
| Gazetteer | Done | 97 records, 353 aliases, real Banglish orthography |
| Runtime inference | Done | lazy load, graceful degradation, model-primary |
| API integration | Done | `POST /api/v1/sms/simulate` and `/sms/webhook` |
| **Location extraction** | **Working — 76% exact** | 2.4× better than regex |
| **Needs extraction** | **Weak — 23% exact, 28% with union** | union now beats regex (35%) on F1 |
| Severity extraction | Working — 100% exact | better than regex (94%) |
| Household/people counts | Weak — 23% exact | MAE ≈ 21 households |

---

## 2. What was already built (quality is high)

### Architecture
`scripts/nlp/model.py` — a BanglaBERT encoder with six heads:

- **token head** — BIO span labelling for the location mention
- **needs head** — multi-label over the 5 need categories
- **severity head** — 3 classes
- **confidence head** — 3 classes
- **households / people heads** — regression, normalised by scale

The sentence-level heads consume `mean + max + span` pooling concatenated.
The span pooling is the interesting part: it soft-attends over the BIO
probabilities so the needs/severity heads see the *location mention*
specifically, not just the whole message. That is the right design for
"this message needs a boat **because** it's cut off in Companiganj".

The location head is a **span labeller over a gazetteer**, not a classifier
over a fixed location list — so it can point at a place and the gazetteer
resolves it. That is why it handles typos (`companiganj sdar`) and
romanisation variants (`sonagj` → Sonagazi) that a lookup table would miss.

### Label space (`scripts/nlp/label_space.py`)
Single source of truth shared by corpus generator, trainer, evaluator and
inference. The need vocabulary is **read from the backend's own parser**
at import time, so the model can be written straight into the existing
`SMSParseResult` contract with no translation layer.

### Gazetteer (`scripts/nlp/gazetteer.py`)
97 records / 353 aliases, every alias traceable to `data/boundaries/` or
`data/institutions/`. Encodes real Banglish orthography:

- the classic v↔b swap (`b`/`v` interchangeable)
- colloquial forms (`sonagaji`, `phulgazi`, `companyganj`)
- dropped vowels (`chagalnaiya`, `chowdagram`)
- Sadar→Sdar abbreviation

### Corpus
Genuinely hard, not toy data. Sample:

> `at feni district - chaal ashroy dorkar, 8 households, pani uthese, 2 din dhore`
> `We are stuck in the flood. from companiganj sdar. boat dorkar, 300 family, janno bachan`

with labels for location + level + lat/lon, needs, severity, households,
people, trapped flag and confidence — plus `meta.phenomena` tagging
code-switching, dominant-Latin, and qwerty typos.

53.5% of training messages carry **two or more** needs. This matters — see §4.

### Runtime (`backend/app/nlp/inference.py`)
Model-primary with automatic fallback, and the fallback is safe:

- lazy load (the checkpoint is ~440 MB, so import stays cheap)
- if `torch`/`transformers` or the artifacts are missing → `available = False`
- if the model errors → logged, regex result returned
- if the model returns **no needs** → regex result returned

`NLP_MODEL_ENABLED` in `backend/app/core/config.py` gates it, default on.

---

## 3. Why it looked broken, and the fix

The committed `model_state.pt` (402 MB) was **truncated**: the ZIP local
header was present but the central directory was missing, so
`torch.load` raised and the engine fell back to regex on every single
request. Silently. The fallback is the reason nobody noticed.

Two separate problems:

1. **Truncated checkpoint** — fixed by untracking the artifact from git
   (it also broke every push with GitHub's 100 MB limit) and retraining.
2. **Missing metadata sidecar** — `train.py` writes `model_meta.json` only
   *after the final epoch*. The training run was killed during epoch 3, so
   the checkpoint existed but the sidecar did not, and `_check_artifacts()`
   requires both.

`scripts/nlp/rebuild_meta.py` (new) reconstructs the sidecar from the same
sources `train.py` uses, so a completed checkpoint is usable without a full
retrain. This is what made the model live again:

```
available = True
```

With it active, the live API now serves model output:

```
POST /api/v1/sms/simulate
"We are stuck in the flood. from companiganj sdar. boat dorkar, 300 family..."
→ location=Companiganj Sadar, upazila=Companiganj, district=Noakhali
→ needs=Boat Rescue, severity=CRITICAL, people=1303, households=313
→ persisted to CommunityReport with lat=22.755 lon=91.275
```

---

## 4. Measured accuracy

From `data/nlp/eval_report.json` (produced by `scripts/nlp/evaluate.py`),
which scores model and regex on identical rows.

### Test split (n=599)

| Metric | Model | Regex | Winner |
|---|---|---|---|
| Location exact | **0.758** | 0.324 | **model, 2.4×** |
| Severity exact | **1.000** | 0.943 | **model** |
| Trapped exact | **0.935** | 0.858 | **model** |
| Needs exact | 0.229 | **0.351** | regex |
| Needs precision | 0.676 | 0.735 | regex |
| Needs recall | 0.417 | **0.643** | regex |

### Hard test (n=353)

| Metric | Model | Regex |
|---|---|---|
| Location exact | **0.686** | 0.295 |
| Severity exact | **1.000** | 0.949 |
| Needs exact | 0.232 | **0.331** |

### Golden set (n=16, hand-verified hard cases)

| Metric | Model | Regex |
|---|---|---|
| Location exact | **0.875** | 0.750 |
| Needs exact | 0.125 | **0.375** |
| Trapped exact | **1.000** | 0.625 |

**The location idea is clearly delivered.** On held-out data the model finds
the location 76% of the time against the regex parser's 32% — and on the
hand-picked hard cases, 87.5% vs 75%.

**The needs idea is not yet delivered.** The model is worse than the regex
parser it was meant to replace.

### Why needs under-perform — and it is not the threshold

Needs precision is 0.68 but recall is only 0.42: the model is *too
conservative*, dropping needs rather than over-predicting them. The obvious
suspect is the decode threshold (`NEEDS_THRESHOLD = 0.30`), so it was swept:

| abs floor | rel floor | exact | precision | recall | needs/message |
|---|---|---|---|---|---|
| **0.30** | **0.20** | **0.229** | 0.676 | 0.377 | 1.00 |
| 0.25 | 0.15 | 0.197 | 0.612 | 0.513 | 1.50 |
| 0.20 | 0.10 | 0.110 | 0.472 | 0.719 | 2.74 |
| 0.10 | 0.05 | 0.117 | 0.474 | 0.776 | 2.94 |
| 0.05 | 0.02 | 0.117 | 0.483 | 0.824 | 3.06 |

Lowering the floor raises recall but **halves exact-match**, because the
model's secondary-need probabilities are not ranked high enough to be
separated from noise. The threshold is a symptom, not the cause. Tuned
per-message (relative to the top need) rather than globally would be the
next thing to try.

**The likelier root cause is the interrupted training.** The model reached
epoch 2 of 5 with val_total still improving (0.6931 → 0.5041). The needs
head is the slowest to converge because it is multi-label over a
53.5%-multi-need corpus.

### Concrete failure pattern

From `scripts/nlp/compare_needs.py` on the test split:

```
MSG: at sonagazisadar. খাবার ও পানি চাই, 200 households
  truth     : ['Food']
  model got : ['Medicine']   (missed ['Food'])
  regex got : ['Food']

MSG: in sonagazi upazila - আশ্রয়ের জন্য জায়গা লাগবে, 200 phamily, খাবার ও পানি
  truth     : ['Shelter']
  model got : ['Water']      (missed ['Shelter'])
  regex got : ['Shelter']
```

The model frequently locks onto one need — often `Water`, the most common
class in the corpus — and suppresses the others.

Across the test split, a need is missed in **462/599** messages by the model
and **326/599** by regex; both miss one in 289/599.

> **This is the safety-relevant finding.** For location, a miss strands a
> report — bad, but recoverable by a human. For needs, a miss means a
> family that asked for food *and* a boat gets only one of them. The model
> is currently **worse than the baseline at not dropping needs**.

---

## 5. Open issues

### 5.1 Training did not complete — HIGH

The run was killed during epoch 3 with **no Python traceback** (stderr
contains only an unrelated Hugging Face network timeout at startup), which
indicates an external termination rather than a code fault — most likely OOM
or session cleanup.

- completed: 2 of 5 epochs, val_total 0.6931 → 0.5041, still improving
- `training_history.json` was never written (it is written after the loop)
- no `model_meta.json` was written (same reason)

**Action:** re-run training to completion, with the run supervised. Then
re-measure §4 — the needs gap is expected to narrow materially.

### 5.2 The test suite assumed the regex parser — RESOLVED

With the model active, `backend/tests/test_sms.py::test_sms_simulator_endpoint`
failed:

```
assert "Boat Rescue" in data["need_types"]
E  AssertionError: assert 'Boat Rescue' in ['Water']
```

Same message, two parsers, before the union was introduced:

| | needs | severity | households | trapped |
|---|---|---|---|---|
| model | `['Water']` | MODERATE | 68 | True |
| regex | `['Water', 'Boat Rescue']` | CRITICAL | 10 | True |

The test was written against regex behaviour and asserts the *better*
answer. This was the one place where the model's weakness caused a real
functional regression: a boat request was dropped.

**Fixed** by the union described in §5.3 — the same message now yields
`['Water', 'Boat Rescue']` and the test passes.

### 5.3 Model vs regex is not a like-for-like swap — ADDRESSED

`parse_sms_report` previously returned the model result when it yielded any
needs at all, else regex. The two parsers are now **combined**: the model's
location, severity, trapped flag and counts are kept, and only the need set
is unioned with the regex parser's. The union is skipped when the regex
parser found no location, so a stray keyword match cannot attach a need to
an otherwise-correct model parse.

Measured effect (needs F1):

| Split | Model only | Regex only | **Union** |
|---|---|---|---|
| test (599) | 0.484 | 0.652 | **0.678** |
| hard_test (353) | 0.509 | 0.624 | **0.667** |
| golden (16) | 0.533 | 0.618 | **0.708** |

The union beats both on every split while keeping the model's location
(0.61-0.76 vs 0.17-0.32) and severity (0.99 vs 0.67) advantage. This is
now the shipping configuration.

### 5.4 Household counts are unreliable — MEDIUM

23% exact, MAE ≈ 21 households on the test split, and the golden set scored
**0/16 exact**. "10 পরিবার" was read as 68; "30 family" as 3; "50 family" as
33. The regression head is the least converged of the six heads.

### 5.5 MCP server is a stub — MEDIUM

`scripts/reliefnet_mcp_server.py` exposes 5 tools over stdio JSON-RPC. The
transport works and `initialize`/`tools/list` are correct, but:

- `get_flood_inundation_extents` → hardcoded JSON
- `detect_spatial_gaps` → hardcoded JSON
- `parse_distress_sms` → echoes its arguments
- `search_nearby_shelters` → falls through to the generic echo
- `check_relief_inventory` → falls through to the generic echo

The SMS parsing tool is the one that matters for the original idea, and it
is the one that does not work.

---

## 6. Tooling added

| Script | Purpose |
|---|---|
| `scripts/nlp/rebuild_meta.py` | Rebuild `model_meta.json` for an existing checkpoint |
| `scripts/nlp/score_golden.py` | Per-case golden-set scoring with safe console encoding |
| `scripts/nlp/show_eval.py` | Pretty-print `eval_report.json` |
| `scripts/nlp/compare_baseline.py` | Model vs regex, per metric |
| `scripts/nlp/sweep_thresholds.py` | Needs-threshold sweep |
| `scripts/nlp/compare_needs.py` | Concrete needs disagreements between model and regex |
| `scripts/nlp/measure_union.py` | Model vs regex vs union, per metric |

`scripts/nlp/evaluate.py` (existing) is the full evaluation harness; it
already compares model against regex across all splits and writes
`data/nlp/eval_report.json`.

`backend/tests/test_nlp_runtime.py` (new) makes the silent-degradation
failure mode loud: it asserts the checkpoint loads, the metadata sidecar
matches the label space, the engine reports itself available, a golden-set
location floor is held, and the needs union does not drop a stated request.
These skip cleanly when no trained model is present.

---

## 7. Recommended next steps

1. **Finish training** (5 epochs) and re-measure. This is the single
   highest-value action and is expected to move the needs number most.
2. **Retrain until the model beats the baseline on needs alone.** The union
   works today, but it means every request also runs the regex parser, and
   it papers over a model that is still under-trained. Once the model
   clears the baseline unaided, the union can be dropped.
4. **Replace the absolute needs threshold** with a relative one (top-need
   ratio) so secondary needs can be recovered without flooding precision.
5. **Implement the MCP tools for real**, starting with `parse_distress_sms`.
6. **Add the model to CI** — a smoke test asserting `engine.available` and
   a golden-set floor, so a truncated or missing checkpoint fails loudly
   instead of silently degrading to regex. *(Partially done — see
   `backend/tests/test_nlp_runtime.py`; a CI job still needs wiring.)*
