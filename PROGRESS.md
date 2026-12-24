# ClinicaLM — progress log

**Read this first when resuming.** It records where the work stands, what was decided and why,
and what to do next. Update it at the end of every piece of work (newest entries at the top of the
log). Last updated: 2026-12-23.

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

- **Development server (from 2026-12-23): Ayyas's laptop**, HP Victus 16, GTX 1650 4 GB, Ryzen 5 5600H,
  39 GB RAM, Windows 11. Repo at `D:\Development\clinicallm`, Python 3.12 venv `.venv`, torch 2.11 cu128
  (CUDA works), `requirements.txt` installed, Ollama 0.40. Visual C++ Redistributable needed for torch.
- Office R&D workstation (where silver_v1 was made): RTX 5090 32 GB, Core Ultra 9 285K, 122 GB RAM,
  Ubuntu 26.04. The notes below on `~/clinicalm` are about this machine.
- Python env: `~/clinicalm/.venv` (uv, Python 3.12). torch 2.11 cu128, transformers 5.21, peft,
  trl, bitsandbytes, spaCy 3.8 + scispaCy 0.6.2, pytest.
- **Pinned because of scispaCy:** numpy 1.26.4, pandas 2.2.3, thinc 8.3, contourpy < 1.3.3.
  Do not upgrade numpy to 2.x.
- Not installed (needs sudo; Ayyas to run):
  `sudo apt install -y git-lfs build-essential cmake htop nvtop tmux libreoffice ttf-mscorefonts-installer`
- Git repo in `~/clinicalm` on `main`; remote `origin` = github.com/isawme2002/clinicalm (**public**,
  Ayyas's choice, 2026-12-23). Repo-local identity: Ayyasamy D <isawme2002@gmail.com>. History was
  rewritten on 2026-12-23 (before the first push) to drop a third-party note; never commit anything
  about other people, signatures or credentials.

## Working from another machine (laptop)

- GitHub (`isawme2002/clinicalm`) holds code, docs and this file only. **Not in git:** `models/` (77 GB),
  `.venv/`, `data/` (silver_v1 etc.), `admin/`. Copy data from the office server with `scp` (office network
  only; its login details are kept out of this public file).
- Laptop set-up from a fresh clone (PowerShell):
  `winget install Python.Python.3.12 Ollama.Ollama Microsoft.VCRedist.2015+.x64`, `py`/`python` -m venv
  `.venv`, `pip install torch==2.11.* --index-url https://download.pytorch.org/whl/cu128`,
  `pip install -r requirements.txt`, then `.venv\Scripts\python.exe scripts\setup_model.py`.
- The laptop generates notes with Gemma 4 E4B (Ollama). It **cannot** run Qwen3-32B/8B generation through
  transformers or QLoRA on a big model; those need the office server (`cd ~/clinicalm` there).
  BERT-sized NER training fits in 4 GB (tried 2026-12-23; see "BERT baseline").
- On Windows the venv python is `.venv\Scripts\python.exe`, not `.venv/bin/python`.
- Always `git pull` before starting and `git push` after committing, so server and laptop stay in sync.

## Project layout

| Path | What |
|---|---|
| `docs/annotation_guidelines.md` | Labels (PROBLEM, DRUG, STRENGTH, DOSE, FREQUENCY, ROUTE, DURATION, TEST, RESULT, PROCEDURE), assertions, JSONL format |
| `lexicon/abbreviations.csv` | 186 Indian clinical abbreviations (thesis contribution) |
| `lexicon/brands.csv` | 126 Indian brands → generic. **All `verified=no`** until checked against CDCI |
| `lexicon/opd_conditions.csv` | 38 common Indian OPD conditions with weights, ages, usual tests and treatment |
| `lexicon/drug_rules.csv` | ~105 generics: allowed forms, dose range, max daily, frequencies, chronic, antibiotic, child age/max dose |
| `clinicalm/notegen.py` | Parse tagged LLM output → spans; split listed problems; form-aware brand swap; abbreviations |
| `clinicalm/rxcheck.py` | Rule-based prescription check (form, dose, frequency, daily max, short course of chronic drug, >1 antibiotic) |
| `scripts/generate_notes.py` | Generator: seeds → local LLM → tagged note → record → rxcheck → `.jsonl` / `.rejects.jsonl` |
| `clinicalm/llm.py` | The two model backends: Ollama (default, laptop) and transformers (original Qwen3, server) |
| `scripts/setup_model.py` | Makes the laptop model `clinicalm-gemma4:e4b` in Ollama (vision/audio part removed, all layers on GPU) |
| `scripts/validate.py` | Offset check + label statistics for a `.jsonl` |
| `scripts/rescore.py` | Re-score pilots (accepted + rejects) with the current parser/checker |
| `scripts/recheck_corpus.py` | New corpus version with the current checker (silver_v1 → silver_v1.1); replays the generator so recovered notes keep their original id and brands |
| `docs/checker_rules.md` | Checker changes with sources, and the limits still unclear |
| `scripts/split.py` + `clinicalm/split.py` | Gold-pool / dev / train split of a silver corpus (near-duplicate-safe, by condition) → `data/generated/split_v1/` |
| `docs/progress_report/make_report.py` | Builds the Project I progress report PDF (`ClinicaLM_Progress_Report.pdf`); all numbers computed from data/lexicons, so re-run after new data |
| `docs/progress_report/deck/` | Source of the 16-slide presentation (Slides artifact https://claude.ai/artifact/DeZawLbsBCZHHxLDNYvVKC); speaker notes in each slide's `<aside>` |
| `docs/progress_report/make_talk_notes.py` | Builds `ClinicaLM_Talking_Points.pdf` (per-slide points, script, likely panel questions) from the deck |
| `clinicalm/ruletag.py` | Lexicon/regex tagger for prescription lines in free text (drugs → generic, strength, dose, frequency, route, duration, abbreviations); used by the demo; also a simple baseline |
| `demo/app.py` + `demo/index.html` | Local demo (stdlib http.server, no new packages): browse silver notes with highlighted entities, and a "try it" tab running ruletag + rxcheck on typed text. Run `.venv/bin/python demo/app.py` → http://localhost:8765 |
| `clinicalm/ner.py` + `scripts/train_ner.py` | BERT baseline: BIO tags over the 10 entity types plus an assertion head for PROBLEM; exact-span scoring |
| `clinicalm/goldrules.py` + `scripts/apply_gold_rules.py` | Applies the frozen rules 1-10 to silver train/dev notes by pattern (never opens the gold pool) → `data/generated/split_v1.1_rules/`, with `changes.jsonl` |
| `scripts/retrain_ablation.py`, `scripts/score_gold_ablation.py` | 4 arms x 3 seeds of the BERT baseline → `models/bert_rules/`; scores on gold and both dev sets, mean ± sample std |
| `tests/` | 71 pytest tests: pipeline, split, model backends, NER labels and scoring, gold rules (`.venv/bin/python -m pytest -q`) |
| `data/raw/` | Downloaded datasets (git-ignored), see `data/README.md` |
| `data/generated/` | Pilot outputs (git-ignored) |
| `models/` | Git-ignored. Server: `Qwen3-8B`, `Qwen3-32B`. Laptop: `bert_ner_v1/` (BERT baseline); the generator lives in Ollama (`ollama list`) |

Run a pilot (laptop; default model Gemma 4 E4B in Ollama, about 10-20 s a note):
```
.venv\Scripts\python.exe scripts\generate_notes.py --n 48 --out data\generated\NAME.jsonl
```
On the server (original setup, the one the report describes; `--model` is now required there):
```
.venv/bin/python scripts/generate_notes.py --n 48 --model models/Qwen3-8B --out ...
.venv/bin/python scripts/generate_notes.py --n 48 --model models/Qwen3-32B --4bit --out ...
```
Check a file with `scripts/validate.py`, compare models with `scripts/rescore.py`.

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
6. **Generator model for silver_v1: Qwen3-32B in 4-bit** (92% vs 58% accepted for 8B; see results).
   It stays available on the server.
7. **Laptop model: Gemma 4 E4B** (`gemma4:e4b-it-qat`, Apache 2.0) through Ollama (2026-12-23; see
   "Laptop model comparison").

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
The table above shows scores at the time of each pilot. **With the current checker** (quote these in documents):
8B v4 26/48 (54%), 32B v4 44/48 (92%), 32B v5 40/48 (83%).
**Decision: Qwen3-32B (4-bit) is the generator.** 8B stays for quick tests only.

**Laptop model comparison (2026-12-23, GTX 1650, n=48, seed 42, rescored with the current checker):**

| Model | Accepted | Bad tags | Bad Rx | Speed |
|---|---|---|---|---|
| Qwen3-32B 4-bit (server, v4) | 42/48 (88%) | 1 | 5 | ~8 s/note |
| **Gemma 4 E4B QAT (laptop)** | **38/48 (79%)** | 2 | 8 | 21 s/note at ~19 tok/s; ~37 tok/s with all layers on GPU |
| Qwen3.5 4B (laptop) | 28/48 (58%) | 7 | 13 | ~43 tok/s |
| Qwen3-8B (server, v4) | 26/48 (54%) | 5 | 17 | - |
| Gemma 4 E2B QAT (laptop) | 26/48 (54%) | 11 | 11 | 5 s/note, ~70 tok/s |

- Confirmation run with the final setup (all layers on GPU), seed 7: **E4B 40/48 (83%)**, the same as
  Qwen3-32B on those seeds (v5, 40/48). Two samples of 48, so read it as "close to 32B", not equal.
- Qwen3.5 9B was not scored: 7 tok/s on this GPU.
- Ayyas settled on E4B (2026-12-23); Qwen3.5 4B/9B and Gemma 4 E2B were removed from the laptop. Only
  `clinicalm-gemma4:e4b` and its base `gemma4:e4b-it-qat` remain (~6 GB, shared weights).
- MedGemma 2 E4B (medical tuning of Gemma 4) was not tried: it has Google's Health AI terms, which
  Ayyas would have to accept first.
- Removing the unused vision/audio projector matters most for speed (Qwen3.5 4B 9.5 → 43 tok/s,
  E4B ~19 → ~37 tok/s). `scripts/setup_model.py` does it.
- Accepted does not mean clinically right: E4B passed "Tab. salbutamol 100 mcg" and Brufen + aspirin in a
  possible ectopic pregnancy. The checker does not look at either.

**silver_v1 (first full run, seed 2026, Qwen3-32B 4-bit, RTX 5090):** 2,000 generated, **1,714 accepted
(85.7%)**; rejects: 33 bad tags, 253 bad Rx. Ran 2026-12-12 18:53:38 → 23:17:22 IST = **4 h 24 min**,
**7.9 s/note, 455 notes/h, 390 accepted notes/h**. 39,616 entities (23.1/note); drugs 4,185 (44% brand);
PROBLEM assertions present 71 / absent 19 / possible 8 / history 2 / family 0.1%; 120 distinct
abbreviations; 37 seed conditions; `validate.py`: 0 invalid records. GPU steady at ~71 °C, 450 W, no throttling.

**silver_v1.1 (2026-12-23, current checker, `scripts/recheck_corpus.py`):** **1,789 accepted (89.5%)** =
1,714 unchanged from v1 + 75 recovered rejects (`"recovered": true`), none newly rejected; rejects 211
(33 bad tags, 178 bad Rx). `validate.py`: 0 invalid. silver_v1 and `split_v1` are untouched. A trial
split with `--keep split_v1/manifest.csv` (not saved in `data/`) gave the same gold 250 and dev 200,
train 1,339 (all 75 new notes), 0 excluded. So gold and dev hold none of the recovered notes. Sources
for the rule changes and the open limits: `docs/checker_rules.md`.

Pilot scores that changed with this checker: 32B v4 42 → **44/48 (92%)**, Gemma 4 E2B 26 → **27/48 (56%)**.
The others are the same. The report and slides quote these current figures (updated 2026-12-23).

**BERT baseline (2026-12-23, laptop):** `google-bert/bert-base-cased`, `split_v1` train 1,264 / dev 200, 5
epochs, batch 8, lr 3e-5, seed 2026, about 11 min, peak GPU 3.4 GiB. Run
`.venv\Scripts\python.exe scripts\train_ner.py` → `models/bert_ner_v1/` (`model.pt`, `metrics.json`,
`dev_predictions.jsonl`, `train.log`).

- **Silver dev scores only show that training works; do not quote them as model results.** Exact-span micro
  F1 0.919, macro 0.887; assertion accuracy on found PROBLEMs 0.986.
- Weak: PROCEDURE F1 0.54 (60 in dev), RESULT 0.77, `history` assertion 0.35 (26 in dev; 161 in train).
  `family` has 9 train and 0 dev examples, so it cannot be scored.
- Untagged repeats of tagged terms are masked from the training loss (silver_v1 unchanged); dev is scored
  strictly against the silver labels.
- On the GTX 1650, 16-bit (`--amp`) is about 5x **slower** than full precision, so it is off by default.
- The script refuses to train on any gold-pool or dev note (checked against `split_v1/manifest.csv`).

**Label-rules retraining (2026-12-23, laptop):** same model and settings as the baseline; 4 arms, seeds 2026-2028,
mean ± sample standard deviation (n−1). Micro F1, exact span.

| Arm (training notes, labels) | Dev F1, rules labels | Gold F1 | Dev F1, silver labels |
|---|---|---|---|
| silver (1,264, silver) = baseline setup | 0.861 ± 0.003 | 0.851 ± 0.002 | 0.923 ± 0.004 |
| notes (1,339, silver) | 0.860 ± 0.004 | 0.850 ± 0.001 | 0.923 ± 0.004 |
| rules (1,264, rules applied) | 0.946 ± 0.003 | 0.932 ± 0.003 | 0.858 ± 0.003 |
| **both (1,339, rules applied)** | **0.947 ± 0.004** | **0.934 ± 0.001** | 0.860 ± 0.003 |

- **Setup picked: `both`**, by mean dev F1 on `split_v1.1_rules/dev.jsonl` (200 notes, rules labels), the same file
  for all arms (Ayyas: pick by dev, not gold). `both` and `rules` are **tied within the spread** (0.947 vs 0.946);
  the 75 recovered notes add nothing measurable. The gain is from the labels.
- **Gold was seen early:** the seed 2026 gold scores of all four arms were computed and reported before the dev
  rule was set. State this in the thesis.
- **Dev favours the rules arms:** its labels come from the same script as their training labels (on silver dev
  labels the order reverses). Do not quote dev scores as model results.
- **Most of the gain is labelling convention.** Training and gold now follow the same rules, which were written
  during Claude's review of the gold notes and then frozen by Ayyas; the rule script was also written by Claude.
  No doctor or person has checked any of it. Do not call 0.934 clinical accuracy.
- Gold per label, baseline setup → picked: RESULT 0.53 → 0.87, TEST 0.78 → 0.93, PROBLEM 0.84 → 0.90,
  PROCEDURE 0.63 → 0.70 (weakest; 100 gold cases), `absent` 0.74 → 0.94. `history` has 18 gold cases: do not quote.
- **Label script:** 8,090 span removals and additions on train (1,339) + dev (200), all by script, no hand edits
  (an edited span counts twice); re-running gives byte-identical files. Check: 40 train notes not used while
  writing the rules, read by Claude, about 10 of 250 changes wrong (4%, mostly in long case-report notes); two
  causes (negation carrying into the next exam system, "any") were fixed after that count. Missed mentions were
  not counted (seen: `DLC normal`, `K 5.1`, fundal height, FHR).
- Runs: `models/bert_rules/<arm>_s<seed>/` (`silver` seed 2026 is `models/bert_ner_v1`), scores in
  `models/bert_rules/gold_scores.json`. About 11 min a run on mains, about 40 min on battery.

## Pending — Ayyas (only he can do)

- Hugging Face account + accept Eka Care dataset terms; `hf auth login` (also speeds downloads).
- SNOMED CT + CDCI registration via NRCeS / MLDS (needed to verify `brands.csv`, Project II).
- Kaggle account (A–Z Medicine Dataset of India).
- Run the `sudo apt install` line above (server).
- Gold notes: all 250 are AI-reviewed (2026-12-23, `docs/gold_review.md`). Ayyas is checking them (2026-12-24):
  first the 50-note sample (`data/generated/gold_check_sample_v1/check_sample.md`, original labels, so agreement can
  be reported), then the other 200 in the corrected batch files (the v2 labels). Send the files back.
- Back up to the server (Ayyas does this himself): `models/bert_ner_v1`, `models/bert_rules`,
  `data/generated/{gold_ai_v1,split_v1.1,split_v1.1_rules}`; SHA-256 of every file in `models/backup_sha256.txt`.

## Next steps

**Deadline: thesis complete by end of April 2027** (Ayyas, 2026-12-13; July was too late). Project I
closes end of January, Project II runs Feb–Mar, April is writing + buffer.

| By | Must be done |
|---|---|
| **31 Dec 2026** | Checker false-positive fixes + rescore silver_v1; near-duplicate/diversity check; train/dev split; first NER baseline (BERT) training end-to-end; mid-term presentation. *Ayyas:* SNOMED CT/MLDS + CDCI registration, HF + Eka Care access, gold notes AI-reviewed (done 2026-12-23). |
| **31 Jan 2027** | Human check of a sample of the AI-reviewed gold set; baselines BERT / Clinical BERT / scispaCy vs QLoRA Qwen; scored on that set; Eka Care external test; Project I write-up. **Project I done.** |
| **28 Feb 2027** | SNOMED CT / ICD-10 / CDCI mapping; small SNOMED knowledge graph for combined concepts (e.g. HTN + HF → hypertensive heart disease). |
| **31 Mar 2027** | ABDM FHIR R4 bundles (Condition, MedicationRequest, Observation); end-to-end evaluation; error analysis. |
| **30 Apr 2027** | Thesis written, final demo, submission. Write chapters as each phase ends, not all in April. |

Risks: SNOMED/CDCI licences take weeks (apply now); the gold set is AI-reviewed and not yet checked by a person;
no clinical review, and the AI review judged 50 of 250 gold notes to have a serious error or unsafe treatment (state both as
limitations). Cut if late:
zero-shot LLM comparison, scispaCy baseline, knowledge graph limited to a handful of combinations.

## Log (newest first)

- **2026-12-24** — Applied Ayyas's zip of corrections as `data/generated/gold_ai_v2/` (6,778 labels; v1 has 6,739):
  72 edits in 61 notes, all applied, identical to the corrected batch files. Added rules 11-24 as guidelines v1.1
  and the counts to `docs/gold_review.md`. Committed and pushed on branch `gold-v2-rules` (Ayyas said yes; Ayyas merges). Still "AI-reviewed". The 50 sample notes are unchanged.
  BERT scores (gold F1 0.934) are on v1; rescore before quoting v2, ideally once after Ayyas's check.
- **2026-12-24** — Ayyas will check the AI-reviewed gold set by hand and wants their name on it. Made
  `data/generated/gold_check_all_v1/` (git-ignored): 8 files of 25 notes with the AI-reviewed labels, flags and a
  `Checked: no` line each, plus the AI labels of the 50 sample notes in a file to open only after `check_sample.md`.
  `read_back.py` there parses returned files and lists differences. Gold data and the "AI-reviewed" wording are
  unchanged; Ayyas's name goes only on notes they have really checked.
- **2026-12-23** — PR #5 (rules 1-10, ablation) is merged. Ayyas said yes to putting the BERT results and their limits
  into the report (now 13 pages: new §5.8 with the four setups and per-label gold F1), slides (artifact updated; new
  slide 13, so limits and plan are 14 and 15) and talking points, and to removing the office server's login details
  from tracked files (this file and `.claude/launch.json`, which now uses relative paths). Git history was not
  rewritten. `make_report.py` now also needs `split_v1.1_rules/` and `models/bert_rules/gold_scores.json`. Branch
  `report-bert-v2`; Ayyas opens and merges the pull request.

- **2026-12-23** — Applied the gold rules to train/dev by script, made `split_v1.1`, ran the 12-run ablation and
  scored it (Results): picked setup `both`, gold F1 0.934 ± 0.001 against 0.851 ± 0.002. Rules 1-10 frozen in
  `annotation_guidelines.md` (now v1.0). Label script and its test committed on branch `train-gold-rules`
  (`b6f94a6`). The two ablation scripts, the frozen rules and this file were committed after it (Ayyas said yes). Then pushed (Ayyas said push); merged as PR #5.

- **2026-12-23** — PR #3 (AI-reviewed wording) is merged into `main`. The later count correction (6,739 gold labels)
  is on branch `gold-count-fix` (Ayyas said yes); merged as PR #4.

- **2026-12-23** — BERT baseline, unchanged, scored on `gold_ai_v1` (250 synthetic notes, AI-reviewed by Claude, no human check), after the rule 10 correction (17 changes): exact-span micro F1 0.853 (P 0.903, R 0.809), macro 0.851, assertion accuracy on found PROBLEMs 0.960. Same notes against silver labels: F1 0.926; silver labels against gold: 0.884. 83% of misses (1,067 of 1,290) were not in silver either. Weak: RESULT 0.53, PROCEDURE 0.64, TEST 0.79, history 0.42 (only 18 cases, too few to quote). Script and outputs: `models/bert_ner_v1/score_gold.py`, `models/bert_ner_v1/gold_ai_v1/`, git-ignored.

- **2026-12-23** — Ayyas agreed to label named test findings as PROBLEM; written into annotation_guidelines.md. The
  50-note check is still open.

- **2026-12-23** — Report (now 12 pages), slides (artifact updated), talking points say **"AI-reviewed"** gold set
  (Ayyas said go ahead). Added silver_v1.1 (1,789), current pilot scores (32B v4 92%, E2B 56%), report §5.7 (AI
  review) and §5.8 (BERT run, no scores), and as a limitation that 50 of 250 gold notes have a serious error or unsafe
  treatment in the AI's judgement. `make_report.py` now reads silver_v1.1 and `gold_ai_v1/`, so it needs both. No
  agreement or BERT score is reported. All wording listed in `docs/gold_review.md` is changed.
  Ayyas said yes ("ok da") to committing and pushing these with the gold review's summary and guideline changes. They
  go on branch `ai-reviewed-gold-docs` (from `main`, since PR #2 is merged); Ayyas opens the PR. The review's script
  stays in `data/generated/gold_ai_v1/` (not in git).

- **2026-12-23** — **AI review of all 250 gold-pool notes** (Claude; no doctor or person has reviewed it, so say
  "AI-reviewed"). Output `data/generated/gold_ai_v1/` (git-ignored; back it up): reviewed labels (5,795 → 6,739
  entities), `corrections.jsonl`, `flags.csv` (50 notes with a high-severity clinical problem, 162 with any).
  Rules used and limits: `docs/gold_review.md`. 50-note check sample with the original labels in
  `data/generated/gold_check_sample_v1/` (Ayyas has not agreed to check it yet). split_v1 and silver files unchanged.
  Report, slides, talking points and guidelines still say "hand-corrected"; not edited yet. Not committed.

- **2026-12-23** — Checker fixes and **silver_v1.1** (Results), committed on branch
  `checker-fixes-silver-v1.1` (Ayyas said yes) and pushed; merged as PR #2 the same day. Fixed combination strengths, oral syrups/powders, route taken from the next drug, "twice
  daily"; drotaverine BD, weekly folic acid, cinnarizine 15 mg and cephalexin BD now allowed, each with a
  source (`docs/checker_rules.md`). Ferrous ascorbate and other unclear limits left as they were. 59 tests
  pass. Note: the pilot table above shows the earlier checker's scores.

- **2026-12-23** — First BERT baseline trained on the laptop (Results): `clinicalm/ner.py`,
  `scripts/train_ner.py`, `tests/test_ner.py`, 39 tests pass. Today's work committed on branch
  `laptop-gemma4-bert-baseline` (Ayyas asked); Ayyas also said yes to pushing it and opening a PR into
  `main`. Pushed, and Ayyas opened https://github.com/isawme2002/clinicalm/pull/1 (merged the same day). The
  laptop had no saved GitHub login; one sign-in got a 403, and `git -c credential.gitHubAuthModes=browser
  push` fixed it. Set the repo-local Git identity on the laptop (same as earlier commits). Next: gold set,
  Clinical BERT.

- **2026-12-23** — Updated the report, slides and talking points with today's figures (laptop model comparison,
  1,264 / 200 / 250 split). Doctor review wording replaced by "hand-corrected gold set" (no doctor is involved;
  who corrects is not decided). Report has new §5.5 (split) and §5.6 (laptop) and a corrected §5.3 (H. pylori and
  TB are not dose-rule faults). New slide 12 (laptop model), so limits/plan are now slides 13/14. No BERT scores
  are reported yet. Uncommitted.

- **2026-12-23** — Laptop is now the development server (Ayyas). Installed Python 3.12, Ollama, VC++
  Redistributable, `.venv` with torch 2.11 cu128 and `requirements.txt`. Compared Gemma 4 E2B/E4B and
  Qwen3.5 4B (Results), made **Gemma 4 E4B** the default. New `clinicalm/llm.py`, `scripts/setup_model.py`,
  `tests/test_llm.py`; `generate_notes.py` now records the model in each record and rejects notes with
  non-English script. Windows fixes: UTF-8 file reads/writes, report PDFs build (fonts, no `pgrep`),
  demo launch config. 33 tests pass, demo runs on silver_v1, silver_v1 untouched. Test outputs:
  `data/generated/laptop_*`. Committed later the same day.

- **2026-12-23** — Train/dev split done (`clinicalm/split.py`, `scripts/split.py`, `tests/test_split.py`, 6 tests
  pass; uncommitted). `data/generated/split_v1/`: **gold_pool 250, dev 200, train 1,264** + `manifest.csv`, seed 2026,
  stratified over 38 seed groups; near-duplicates (word 3-gram Jaccard ≥ 0.5) kept on one side. No exact copies, but
  notes are alike (closest train note: median 0.31), so silver-dev scores will look optimistic. Sizes are
  Ayyas's to confirm (`--gold`, `--dev`; `--force` to redo, only before gold review starts). After checker fixes,
  split v1.1 with `--keep split_v1/manifest.csv` so gold/dev do not change. **Never train on `gold_pool.jsonl`.**

- **2026-12-23** — Laptop: read the whole project and silver_v1 (read-only; no code or data changed). **Laptop has no
  Python/.venv**, so tests and the checker were not run. Findings from `silver_v1.rejects.jsonl`:
  - Look wrongly rejected: formoterol given the whole combination strength (13 notes), oral ORS / oral
    lactulose (up to 22; "Tab. lactulose" is a real error), drotaverine BD (16), weekly folic acid (10).
  - TB: rejected lines say e.g. "150 mg 1 tab OD" (no tablet count), an underdose as written, not a divided
    dose. H. pylori: no checker reject; the 7 pylori rejects are broken tags. So report §5.3 and slide 12 need
    correcting. Ferrous ascorbate rejects (31) are "300 mg OD", not BD: ask the doctor.
  - `parse_frequency` reads "twice daily" as OD (no drug in silver_v1 affected). `rescore.py` only prints and
    redraws brands, so a v1.1 should keep accepted v1 records as they are and only add recovered rejects.
  - Label gaps: ~280 repeat mentions of tagged terms left untagged (236 notes). 752/4185 drug mentions have no
    rule; some generics are misspelt ("cefexime" 23).
  - From code, not run: `open()` without `encoding="utf-8"` will likely break demo/validate/rescore on Windows.

- **2026-12-23** — Added `requirements.txt` (pinned versions from the server venv; torch installed separately
  per CUDA) so the laptop can rebuild the environment.

- **2026-12-23** — Zipped data for the laptop: `~/Downloads/clinicalm-data-2026-12-23.zip` (179 MB, 45 files,
  `data/raw` + `data/generated`; unzip at repo root). `models/` not copied: laptop will use smaller models.

- **2026-12-23** — Added "Working from another machine" section for the laptop Claude.

- **2026-12-23** — Published to public GitHub repo isawme2002/clinicalm (`main`, default branch):
  secret scan clean, .gitignore extended (env/keys/credentials/build output), third-party note removed
  from all history. Server pushes with deploy key `~/.ssh/id_ed25519` ("ayyas-clinicalm", write access).
  Laptop: install Git for Windows, add its own key, `git clone git@github.com:isawme2002/clinicalm.git`.

- **2026-12-14** — Roll No. PA2511AIH08, "Semester III" and programme name "M.S. in Artificial Intelligence & Cyber Security" added to the report title page and the cover slide.

- **2026-12-14** — Slide 13, report and talking points now say "Target: Project I complete" for Jan 2027, so it is not read as already done.

- **2026-12-13** — Ayyas: thesis must finish by April 2027. Re-planned timeline (Next steps), updated
  slide 13 (republished), report section 7 and talking points.

- **2026-12-13** — silver_v1 finished (numbers in Results). Rebuilt progress report (also fixed
  `make_report.py` thinking the run was still going because `pgrep -f` matched shell commands), updated
  slides 10 and 14 (artifact republished) and the talking-points PDF. Not yet done: rescore, reading ~30
  notes, diversity check, train/dev split.

- **2026-12-12** — Demo UI for the presentation: `demo/app.py` (silver-note viewer with entity colours,
  assertions, brand→generic, abbreviations, per-note checker result; "try it" tab with 4 samples: OPD
  fever, wrong Rx, child dose, chronic OK). New `clinicalm/ruletag.py` + 2 tests (24 total). Known: lexicon
  has no plain "Montair" brand (only Montair-LC), so it is not recognised.
- **2026-12-12** — Presentation: 14-slide deck as a Slides artifact (link above; slide 10 numbers updated
  to the final run on 2026-12-13) + 6-page talking-points PDF with timing
  and 7 likely panel questions. Next: demo UI (note viewer + live abbreviation/brand/checker tools).
- **2026-12-12** — IIT Patna asked for a Project I progress report (PDF, no template) followed by an
  online panel presentation (date not announced yet). Built `docs/progress_report/make_report.py` → 10-page
  report (abstract, intro, related work with 18 refs, data survey, method, results, limitations, timeline).
  Roll number left blank (not known). Pilots re-scored with the current checker: 8B 26/48 (54%), 32B 42/48
  (88%), v5 40/48 (83%). Reading rejects showed checker false positives to fix: ferrous-salt elemental
  strengths, divided TB doses, H. pylori triple therapy, weekly folic acid, drotaverine BD; accepted notes
  sometimes have k/c/o diseases contradicted by results and route written after the drug.
- **2026-12-12** — Child dose limits (`child_age`, `child_max_dose` columns; 0 = avoid in children,
  age read from the note's "7M"/"12 yr F" opening), adult TB drug rules + HRZE synonyms, 22 tests.
  32B pilots rescored: v4 88%, v5 83%. Generator flushes per batch and prints an ETA. Started the
  2,000-note overnight run (`silver_v1`).
- **2026-12-12** — First commit (now ccf7800 after the email rewrite): pipeline, lexicons, tests, docs. Data, models and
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
