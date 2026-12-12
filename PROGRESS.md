# ClinicaLM — progress log

**Read this first when resuming.** It records where the work stands, what was decided and why,
and what to do next. Update it at the end of every piece of work (newest entries at the top of the
log). Last updated: 2026-12-12.

## Who and what

- **Student:** Ayyasamy D ("Ayyas"), Senior Software Architect, Objective Medical Systems (OMS).
  IIT Patna M.S. (AI & Cyber Security), academic year 2026-27. Talk to him in casual Tanglish and
  call him "da" (not "na").
- **Supervisor:** Sampath Kumaran Ganesan, Data Scientist, OMS.
- **Thesis title:** "Adapting Large Language Models to Extract and Standardise Information from
  Indian Clinical Notes and Prescriptions". Problem statement (Annexure-I + signed Annexure-II)
  submitted 29 Oct 2026. Copies are in `admin/` (git-ignored; holds both signatures).
- **Scope:** Indian clinical notes/prescriptions → entity extraction (NER + negation) →
  SNOMED CT / ICD-10 / CDCI codes → FHIR (ABDM). Project I (Sem 3): data, lexicon, NER.
  Project II (Sem 4): normalisation, SNOMED knowledge graph (Sampath's idea), FHIR, evaluation.
- **Data rule:** public / synthetic data only. No real OMS or hospital patient notes, no
  prescription photos from friends or family (DPDP Act 2023).

## Machine and environment

- Office R&D workstation (approved by Ayyas for thesis work): RTX 5090 32 GB, Core Ultra 9 285K,
  122 GB RAM, Ubuntu 26.04. Ayyas's own laptop (HP Victus, 4 GB GPU) is backup only.
- Python env: `~/clinicalm/.venv` (uv, Python 3.12). torch 2.11 cu128, transformers 5.21, peft,
  trl, bitsandbytes, spaCy 3.8 + scispaCy 0.6.2, pytest.
- **Pinned because of scispaCy:** numpy 1.26.4, pandas 2.2.3, thinc 8.3, contourpy < 1.3.3.
  Do not upgrade numpy to 2.x.
- Not installed (needs sudo; Ayyas to run):
  `sudo apt install -y git-lfs build-essential cmake htop nvtop tmux libreoffice ttf-mscorefonts-installer`
- Git repo in `~/clinicalm` on `main` (no remote). Repo-local identity: Ayyasamy D. First commit 5edf646.

## Project layout

| Path | What |
|---|---|
| `docs/annotation_guidelines.md` | Labels (PROBLEM, DRUG, STRENGTH, DOSE, FREQUENCY, ROUTE, DURATION, TEST, RESULT, PROCEDURE), assertions, JSONL format |
| `lexicon/abbreviations.csv` | 186 Indian clinical abbreviations (thesis contribution) |
| `lexicon/brands.csv` | 126 Indian brands → generic. **All `verified=no`** until checked against CDCI |
| `lexicon/opd_conditions.csv` | 38 common Indian OPD conditions with weights, ages, usual tests and treatment |
| `lexicon/drug_rules.csv` | ~100 generics: allowed forms, dose range, max daily, frequencies, chronic, antibiotic |
| `clinicalm/notegen.py` | Parse tagged LLM output → spans; split listed problems; form-aware brand swap; abbreviations |
| `clinicalm/rxcheck.py` | Rule-based prescription check (form, dose, frequency, daily max, short course of chronic drug, >1 antibiotic) |
| `scripts/generate_notes.py` | Generator: seeds → local LLM → tagged note → record → rxcheck → `.jsonl` / `.rejects.jsonl` |
| `scripts/validate.py` | Offset check + label statistics for a `.jsonl` |
| `scripts/rescore.py` | Re-score pilots (accepted + rejects) with the current parser/checker |
| `tests/test_pipeline.py` | 17 pytest tests (`.venv/bin/python -m pytest -q`) |
| `data/raw/` | Downloaded datasets (git-ignored), see `data/README.md` |
| `data/generated/` | Pilot outputs (git-ignored) |
| `models/` | Local LLMs (git-ignored): `Qwen3-8B`, `Qwen3-32B` (both downloaded) |

Run a pilot:
```
.venv/bin/python scripts/generate_notes.py --n 48 --out data/generated/NAME.jsonl            # 8B
.venv/bin/python scripts/generate_notes.py --n 48 --model models/Qwen3-32B --4bit --out ...  # 32B
.venv/bin/python scripts/validate.py data/generated/NAME.jsonl
```

## Key decisions (and why)

1. **Silver data is generated, not collected.** No public annotated Indian clinical NER dataset
   exists. Mendeley "Indian notes" are template-made (10 diagnoses, no c/o / h/o) → only a
   negative example. Augmented Clinical Notes (30K case reports) and Asclepius are the seeds /
   pre-training data. Eka Care's 288 real prescriptions = real-world test set (needs HF account).
2. **LLM writes inline tags** (`<PROBLEM assertion="present">fever</PROBLEM>`); spans are computed
   from the tags so offsets are always exact.
3. **Generic → brand swap is deterministic** after generation, so the normalisation label
   (generic) is known exactly. Brand form must match the written route (no Budecort for tablets).
4. **Seeds: 90% invented scenarios from common OPD conditions, 10% case reports.** Case reports
   are rare/exotic diseases even after keyword filtering.
5. **Prescription checker rejects clinically wrong notes** (Tab. ceftriaxone, flunarizine 50 mg BD,
   metformin x 5d, two antibiotics). Known false positive: H. pylori therapy (clarithromycin +
   metronidazole/amoxicillin) is flagged as two antibiotics.
6. **Generator model: Qwen3-32B in 4-bit** (92% vs 58% accepted for 8B; see results).

## Results so far

| Pilot | Model / seeds | Accepted | Notes |
|---|---|---|---|
| v1 | 8B, case reports | 23/24 | Assertions wrong (k/c/o DM → history), merged lists |
| v2 | 8B, case reports, better prompt | 22/24 | Labels fixed; clinically odd Rx, exotic diseases |
| v3 | 8B, 70% scenarios | 21/24 | Realistic OPD notes; Rx errors (Tab. ceftriaxone, ORS HS) |
| v4 8B | 8B, 90% scenarios + rxcheck, n=48, seed 42 | **28/48 (58%)** rescored | 5 bad tags, 15 bad Rx (zinc 150 mg, bisoprolol 50 mg BD, Tab. ceftriaxone, metformin x 5d) |
| v4 32B | Qwen3-32B 4-bit, same 48 seeds | **44/48 (92%)** rescored | 1 bad tag, 3 bad Rx. Clinically much better (correct HF/angina regimens, paediatric zinc 10 mg). 6.5 min / 48 notes (~8 s/note). Left: "k/c/o chronic illness" filler, extras contradicting case (prostatectomy + BPH), k/c/o for non-diseases, adult montelukast dose for a 12-year-old |
| v5 32B | 32B, new seed 7, k/c/o + extras prompt fixes | **41/48 (85%)** | k/c/o now used correctly for patient diseases; "k/c/o chronic illness" filler down to 2. Rejects are real errors (levetiracetam/phenytoin/metformin x 5d, ferrous ascorbate 300 mg, betahistine OD). Still slips through: "COPD on montelukast" |

Scores use `scripts/rescore.py` (re-parses raw LLM output with the current checker), so both models are judged by the same rules.
**Decision: Qwen3-32B (4-bit) is the generator.** 8B stays for quick tests only.

## Pending — Ayyas (only he can do)

- Hugging Face account + accept Eka Care dataset terms; `hf auth login` (also speeds downloads).
- SNOMED CT + CDCI registration via NRCeS / MLDS (needed to verify `brands.csv`, Project II).
- Kaggle account (A–Z Medicine Dataset of India).
- Run the `sudo apt install` line above. Confirm laptop GPU model.
- Find a doctor to review ~200 gold notes later.

## Next steps

1. Add TB drugs and paediatric dose limits to `drug_rules.csv` (Rifampicin 150 mg adult passed unchecked; montelukast 10 mg in a 12-year-old).
2. Scale: generate ~2,000 notes overnight with 32B (~8 s/note, ~4.5 h); then dedupe and check diversity.
3. Build a gold subset for doctor review, then start the NER baselines (BERT / ClinicalBERT) and QLoRA fine-tuning.

## Log (newest first)

- **2026-12-12** — First commit (5edf646): pipeline, lexicons, tests, docs. Data, models and
  admin/ stay git-ignored.
- **2026-12-12** — Qwen3-32B downloaded. 32B pilot: 92% accepted vs 8B 58% (same seeds, same
  checker) → 32B chosen. Checker fixes: "60,000 IU", PRN = SOS, route only from text right before
  the drug, chronic-drug minimum lowered to 7 days (Indian OPD prescribes till next review). Added
  `scripts/rescore.py`. Prompt fixes for k/c/o misuse and contradictory extras; pilot v5 (seed 7)
  85% accepted.
- **2026-12-12** — Added this file and CLAUDE.md. Prescription checker + drug rules, form-aware
  brand swap, combination-name normalisation, 4-bit loading, assertion prompts, 17 tests.
  Ran 8B pilot v4 (above). Started Qwen3-32B download.
- **2026-12-12** — Started Project I: annotation guidelines, abbreviation lexicon, brand list,
  generator with Qwen3-8B, pilots v1–v3, OPD conditions list. Moved annexure files to `admin/`.
- **2026-10-29** — Downloaded and analysed Mendeley, Augmented Clinical Notes, Asclepius
  (`data/README.md`); fixed numpy/scispaCy conflict. Problem statement submitted.
- **2026-10-28** — Set up `.venv`, verified GPU. Drafted Annexure-I and Annexure-II.
