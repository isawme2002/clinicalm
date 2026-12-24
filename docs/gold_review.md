# AI review of the gold pool (gold_ai_v1 and gold_ai_v2)

Reviewed on 2026-12-23. **The reviewer is an AI (Claude). No doctor or other person has reviewed these
labels or flags.** Call this set "AI-reviewed", never "hand-corrected", "physician-reviewed" or
"human-annotated". The notes themselves were written by another AI (Qwen3-32B), so the set is synthetic.

## What was done

All 250 notes of `data/generated/split_v1/gold_pool.jsonl` were read, and their entity labels and
assertions corrected, starting from the generator's silver labels. The rule checker, the local language
model and the trained BERT were not used. After the reading pass, plain text searches listed places
where a rule had been applied in one note and missed in another; each was then decided by reading.
`split_v1`, `silver_v1` and `silver_v1.1` are unchanged.

| | Silver labels | AI-reviewed (v1) | v2 (2026-12-24) |
|---|---|---|---|
| Entities | 5,795 | 6,739 | 6,778 |

From the silver labels to v1, 242 of 250 notes changed: 992 entities added (358 RESULT, 305 PROBLEM, 277 TEST, 52 other), 139 spans
changed, 70 labels changed, 48 removed, 42 assertions changed, 37 drug names or brand flags changed.

## Second version: gold_ai_v2 (2026-12-24)

Another AI (Claude) session checked the 200 gold notes outside the 50-note sample against rules 1-10, and
Ayyas accepted 14 new decisions (rules 11-24 in `annotation_guidelines.md`, v1.1). **This is still
AI-reviewed:** no person has checked the notes. The 72 edits change 61 notes: 49 labels added, 34 spans
changed, 10 removed, 9 labels and 8 assertions changed. The 50 sample notes are the same in v1 and v2.

| Label | v1 | v2 | Assertion | v1 | v2 |
|---|---|---|---|---|---|
| PROBLEM | 1,918 | 1,918 | present | 1,344 | 1,359 |
| TEST | 1,232 | 1,263 | absent | 413 | 409 |
| RESULT | 716 | 719 | possible | 141 | 132 |
| DRUG | 649 | 650 | history | 18 | 16 |
| FREQUENCY | 589 | 593 | family | 2 | 2 |
| STRENGTH | 563 | 560 | | | |
| ROUTE | 534 | 536 | | | |
| DURATION | 388 | 386 | | | |
| PROCEDURE | 100 | 100 | | | |
| DOSE | 50 | 53 | | | |

The BERT gold scores in the report were measured on **v1**. Rescore before quoting any score on v2.

## Files (in `data/generated/`, which is git-ignored, so back them up)

| Path | What |
|---|---|
| `gold_ai_v1/gold_ai_reviewed.jsonl` | The 250 reviewed notes (`review: "AI-reviewed (Claude)"`) |
| `gold_ai_v1/corrections.jsonl` | One line per correction: note, action, before, after, context |
| `gold_ai_v1/flags.csv` | Clinical content that looks wrong or unsafe, with severity and reason |
| `gold_ai_v1/review_edits/`, `apply_review.py` | The reviewer's edits and the script that applies them (rebuilds the same file) |
| `gold_ai_v2/gold_ai_reviewed.jsonl` | The 250 notes after the second pass |
| `gold_ai_v2/corrections_20261224.jsonl`, `apply_v2.py` | The 72 edits and the script that applies them to v1 |
| `gold_check_sample_v1/` | 50 random notes (seed 2026) with the **original** labels, for Ayyas's own check |

## Rules used where the guidelines are silent or unclear

These began as the reviewer's choices. Ayyas froze all ten on 2026-12-23, and the frozen text is now in
`annotation_guidelines.md`. Freezing them did not change any gold label. Rules 11-24 came later (v2, above).

1. A named disease or abnormality inside a test result ("CXR: infiltrate", "ECG: LVH") is PROBLEM with an
   assertion. Values, "normal / positive / negative" and descriptive text are RESULT. In a list of values,
   each test name is TEST and each value RESULT. **This differs most from the silver labels.**
2. Negated findings are PROBLEM `absent`; the span leaves out "no".
3. Normal examination shorthand (GC fair, CVS S1S2+, RS NVBS/BLAE, P/A soft, CNS NFND, PICCLE, afebrile)
   is not labelled. Vital signs with values are TEST + RESULT.
4. DURATION is for drugs only.
5. A conditional mention ("r/v if bleeding") is `possible`; if the patient already has it ("if fever
   persists") it is `present`. There is no "hypothetical" class.
6. "h/o" of an ongoing condition is `present`, of a resolved one `history`. "k/c/o X" is `present` even when
   it looks like a generator slip.
7. Drug classes in advice or history (NSAIDs, antibiotics) are not labelled. A preparation written as a
   prescribed item (antacid, cough syrup, ORS) is DRUG.
8. IM / IV / SC are ROUTE; "1 tab" and "2 puffs" are DOSE; per-kg rates and vol% are DOSE; SOS and PRN are
   FREQUENCY.
9. Unspecific words ("symptoms", "chronic illness", "red flags") are not labelled.
10. Surgery and therapeutic procedures are PROCEDURE; diagnostic endoscopy and angiography are TEST; general
    advice (diet, physiotherapy) is not labelled.

## Clinical flags

197 flags on 162 notes. By the worst flag on each note: **50 high**, 64 medium, 48 low. They come from the
reviewer's own medical knowledge and were not checked against a guideline one by one; verify any that the
thesis quotes. Recurring high-severity patterns:

- Dengue NS1 positive but called "viral fever" (notes 61, 62, 148, 155, 173, 201).
- Cholecalciferol 60,000 IU daily or with no interval (37, 99, 117, 159, 229).
- Heart failure managed at home, often with a beta-blocker started while congested (81, 92, 106, 230, 250).
- Chest pain or tightness without ECG or troponin (30, 70, 122, 179, 224, 233, 249).
- Females diagnosed with benign prostatic hyperplasia (118, 156).
- Also: metoprolol in 2:1 AV block (24), telmisartan with ramipril (221), NSAIDs in kidney disease (133, 235),
  a non-existent drug "treatolol" (241).

Note numbers are the line numbers in `gold_pool.jsonl`.

## Limits to state in the thesis

- One AI reviewer, working from the silver labels (not blind to them), so it may have left silver errors in
  place.
- The notes and the review both come from large language models.
- The BERT baseline was trained on silver labels, which follow different habits (rule 1, vital signs,
  lab values). Part of any score drop on this set will be convention, not model error.
- Ayyas's 50-note check also starts from the silver labels, which raises apparent agreement.
- Rules 11-24 were written after the AI review and applied to 200 of the 250 notes. Apply them to the 50 sample
  notes after that check, before using v2 as one consistent set. The training data follows rules 1-10 only.
- `ROUTE` holds both routes (IV, IM, SC) and dose forms (Tab., cream, inhaler), and the TEST / PROCEDURE split is
  this project's convention. SNOMED CT and ABDM/FHIR differ, so the coding stage needs a mapping.

## Wording

The report, slides, talking points, annotation guidelines and `PROGRESS.md` were changed from
"hand-corrected" to "AI-reviewed" on 2026-12-23, and the PDFs and slides were rebuilt.
