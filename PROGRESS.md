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
- Git repo in `~/clinicalm` on `main`; remote `origin` = github.com/isawme2002/clinicalm (**public**,
  Ayyas's choice, 2026-12-23). Repo-local identity: Ayyasamy D <isawme2002@gmail.com>. History was
  rewritten on 2026-12-23 (before the first push) to drop a third-party note; never commit anything
  about other people, signatures or credentials.

## Working from another machine (laptop)

- GitHub (`isawme2002/clinicalm`) holds code, docs and this file only. **Not in git:** `models/` (77 GB),
  `.venv/`, `data/` (silver_v1 etc.), `admin/`. Copy data with
  `scp -r oms@192.168.10.253:/home/oms/clinicalm/data .` (office network only).
- Laptop = HP Victus, GTX 1650 4 GB, Windows 11: fine for code, report, slides, demo, writing, small BERT
  runs. **Cannot** run Qwen3-32B/8B generation or QLoRA; do GPU work on the server (RTX 5090) over SSH
  (`ssh oms@192.168.10.253`, then `cd ~/clinicalm`).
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
| `scripts/validate.py` | Offset check + label statistics for a `.jsonl` |
| `scripts/rescore.py` | Re-score pilots (accepted + rejects) with the current parser/checker |
| `docs/progress_report/make_report.py` | Builds the Project I progress report PDF (`ClinicaLM_Progress_Report.pdf`); all numbers computed from data/lexicons, so re-run after new data |
| `docs/progress_report/deck/` | Source of the 14-slide presentation (Slides artifact https://claude.ai/artifact/DeZawLbsBCZHHxLDNYvVKC); speaker notes in each slide's `<aside>` |
| `docs/progress_report/make_talk_notes.py` | Builds `ClinicaLM_Talking_Points.pdf` (per-slide points, script, likely panel questions) from the deck |
| `clinicalm/ruletag.py` | Lexicon/regex tagger for prescription lines in free text (drugs → generic, strength, dose, frequency, route, duration, abbreviations); used by the demo; also a simple baseline |
| `demo/app.py` + `demo/index.html` | Local demo (stdlib http.server, no new packages): browse silver notes with highlighted entities, and a "try it" tab running ruletag + rxcheck on typed text. Run `.venv/bin/python demo/app.py` → http://localhost:8765 |
| `tests/test_pipeline.py` | 24 pytest tests (`.venv/bin/python -m pytest -q`) |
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

**silver_v1 (first full run, seed 2026, Qwen3-32B 4-bit, RTX 5090):** 2,000 generated, **1,714 accepted
(85.7%)**; rejects: 33 bad tags, 253 bad Rx. Ran 2026-12-12 18:53:38 → 23:17:22 IST = **4 h 24 min**,
**7.9 s/note, 455 notes/h, 390 accepted notes/h**. 39,616 entities (23.1/note); drugs 4,185 (44% brand);
PROBLEM assertions present 71 / absent 19 / possible 8 / history 2 / family 0.1%; 120 distinct
abbreviations; 37 seed conditions; `validate.py`: 0 invalid records. GPU steady at ~71 °C, 450 W, no throttling.

## Pending — Ayyas (only he can do)

- Hugging Face account + accept Eka Care dataset terms; `hf auth login` (also speeds downloads).
- SNOMED CT + CDCI registration via NRCeS / MLDS (needed to verify `brands.csv`, Project II).
- Kaggle account (A–Z Medicine Dataset of India).
- Run the `sudo apt install` line above. Confirm laptop GPU model.
- Find a doctor to review ~200 gold notes later.

## Next steps

**Deadline: thesis complete by end of April 2027** (Ayyas, 2026-12-13; July was too late). Project I
closes end of January, Project II runs Feb–Mar, April is writing + buffer.

| By | Must be done |
|---|---|
| **31 Dec 2026** | Checker false-positive fixes + rescore silver_v1; near-duplicate/diversity check; train/dev split; first NER baseline (BERT) training end-to-end; mid-term presentation. *Ayyas:* SNOMED CT/MLDS + CDCI registration, HF + Eka Care access, find the reviewing doctor. |
| **31 Jan 2027** | Gold set ~200 notes, doctor-reviewed, with agreement; baselines BERT / Clinical BERT / scispaCy vs QLoRA Qwen; Eka Care external test; Project I write-up. **Project I done.** |
| **28 Feb 2027** | SNOMED CT / ICD-10 / CDCI mapping; small SNOMED knowledge graph for combined concepts (e.g. HTN + HF → hypertensive heart disease). |
| **31 Mar 2027** | ABDM FHIR R4 bundles (Condition, MedicationRequest, Observation); end-to-end evaluation; error analysis. |
| **30 Apr 2027** | Thesis written, final demo, submission. Write chapters as each phase ends, not all in April. |

Risks: SNOMED/CDCI licences take weeks (apply now); doctor availability for the gold set. Cut if late:
zero-shot LLM comparison, scispaCy baseline, knowledge graph limited to a handful of combinations.

## Log (newest first)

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
