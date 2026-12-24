# ClinicaLM annotation guidelines (v1.1, 2026-12-24)

These rules say what to mark in an Indian clinical note or prescription, and how. They apply both
to the labels the generator produces automatically (silver labels) and to the subset that is
reviewed for the benchmark (gold labels).

## Entity types

| Label | What it covers | Examples |
|---|---|---|
| `PROBLEM` | Diagnoses, symptoms, signs, abnormal findings, known conditions | `fever`, `DM`, `HTN`, `pedal oedema`, `k/c/o CKD` -> mark `CKD` |
| `DRUG` | A medicine, by brand or generic name, including combinations | `Dolo 650`, `Pan-D`, `metformin`, `Inj. Monocef` -> mark `Monocef` |
| `STRENGTH` | Strength of one unit of the drug | `500 mg`, `40mg`, `60K` |
| `DOSE` | How much is taken at a time | `1 tab`, `2 puffs`, `10 ml`, `½ tab` |
| `FREQUENCY` | How often | `OD`, `BD`, `TDS`, `HS`, `SOS`, `1-0-1`, `once weekly` |
| `ROUTE` | How it is given | `PO`, `IV`, `IM`, `SC`, `Inj.`, `Tab.`, `Syp.` |
| `DURATION` | For how long | `x 5 days`, `x 1/12`, `for 2 wks`, `to continue` |
| `TEST` | An investigation or examination | `CBC`, `HbA1c`, `RFT`, `USG abdomen`, `ECG` |
| `RESULT` | The value or finding of a test | `9.2%`, `WNL`, `normal`, `Hb 8.1` -> mark `8.1` |
| `PROCEDURE` | Surgery or procedure done or planned | `PTCA`, `LSCS`, `appendicectomy` |

Notes:

- When a regimen is written as `1-0-1` it is marked `FREQUENCY` (morning-afternoon-night).
- `Tab.`, `Cap.`, `Syp.`, `Inj.` before a drug name are marked `ROUTE` only when they are the
  only route information; the drug name itself is still a separate `DRUG` span.
- Mark the shortest span that carries the meaning. `c/o fever x 3 days` -> `PROBLEM` = `fever`,
  `DURATION` is not marked for symptoms (only for drugs).
- A named disease or abnormality reported by a test is `PROBLEM` with an assertion, not `RESULT`
  (agreed 2026-12-23): `ECG: LVH` -> `ECG` = `TEST`, `LVH` = `PROBLEM` (`present`); `CXR: no infiltrate`
  -> `infiltrate` = `PROBLEM` (`absent`). Values, `normal`, `positive`, `negative` and descriptive text
  stay `RESULT`. In a list of values, mark each test name `TEST` and each value `RESULT`.

## Frozen rules 1-10 (2026-12-23)

Ayyas froze these on 2026-12-23. They settle what the sections above leave silent or unclear, and they
are what the AI review of the gold pool used (`docs/gold_review.md`). The numbers are cited elsewhere,
so do not renumber them. Do not change a rule without a new dated version of this file.

1. A named disease or abnormality inside a test result (`CXR: infiltrate`, `ECG: LVH`) is `PROBLEM` with
   an assertion. Values, `normal` / `positive` / `negative` and descriptive text are `RESULT`. In a list
   of values, each test name is `TEST` and each value `RESULT`.
2. Negated findings are `PROBLEM` `absent`; the span leaves out "no".
3. Normal examination shorthand (`GC fair`, `CVS S1S2+`, `RS NVBS/BLAE`, `P/A soft`, `CNS NFND`,
   `PICCLE`, `afebrile`) is not labelled. Vital signs with values are `TEST` + `RESULT`.
4. `DURATION` is for drugs only.
5. A conditional mention (`r/v if bleeding`) is `possible`; if the patient already has it
   (`if fever persists`) it is `present`. There is no "hypothetical" class.
6. `h/o` of an ongoing condition is `present`, of a resolved one `history`. `k/c/o X` is `present` even
   when it looks like a generator slip.
7. Drug classes in advice or history (NSAIDs, antibiotics) are not labelled. A preparation written as a
   prescribed item (antacid, cough syrup, ORS) is `DRUG`.
8. IM / IV / SC are `ROUTE`; `1 tab` and `2 puffs` are `DOSE`; per-kg rates and vol% are `DOSE`; `SOS` and
   `PRN` are `FREQUENCY`.
9. Unspecific words ("symptoms", "chronic illness", "red flags") are not labelled.
10. Surgery and therapeutic procedures are `PROCEDURE`; diagnostic endoscopy and angiography are `TEST`;
    general advice (diet, physiotherapy) is not labelled.

## Rules 11-24 (2026-12-24)

Ayyas accepted these on 2026-12-24. They settle questions that rules 1-10 leave open. They were
applied to the 200 notes of the gold batches on the same day (`corrections_20261224.jsonl`).

11. In a Widal report, `O` and `H` are each `TEST` and each titre is `RESULT`: `Widal: O 1:80, H 1:160`
    -> `Widal` = `TEST`, `O` = `TEST`, `1:80` = `RESULT`, `H` = `TEST`, `1:160` = `RESULT`.
12. A negative phrase inside a stool or urine report (`no pus cells`, `no RBCs`, `no ova/cyst`) is
    `RESULT`, with "no" inside the span. Rule 2 applies to diseases and abnormalities, not to these.
13. A condition named by a scan is `PROBLEM` (`intrauterine pregnancy`, `polycystic ovaries`). A
    description of what the scan shows is `RESULT` (`gestational sac with fetal pole`,
    `16 weeks gestation`).
14. A diagnosis written after `Dx:` with no doubt word is `present`, even when a test is pending.
    `possible` needs a doubt word in the note: `?`, `r/o`, `suspected`, `probable`, `likely`.
15. An amount in mg, mcg, g, IU or % is `STRENGTH`, also for a single injection. `DOSE` is a count
    or a volume: `1 tab`, `2 puffs`, `2 sprays`, `15 ml`, `10 units`.
16. `as per weight band` is `DOSE`.
17. The `DRUG` span is the drug name only. A form word after it (`nasal spray`, `cream`, `eye drops`)
    is `ROUTE` when no other route is written for that drug; otherwise it is not labelled.
18. `ORS` followed by a brand (`ORS Electral`) is two `DRUG` spans for the same drug.
19. A named substance in advice (`avoid iron, calcium supplements`) is `DRUG`. Rule 7 still applies
    to classes (NSAIDs, antibiotics).
20. Arthroscopy, laparoscopy and cystoscopy written as an operation that was done are `PROCEDURE`.
    Rule 10's `TEST` is for a scope done only to look (OGD, colonoscopy, a planned endoscopy).
21. `inhaler` written after a drug name is `ROUTE`.
22. Fluids given as treatment (`IV fluids`) are `DRUG`, as one span.
23. Tobacco use, alcohol abuse and sexual assault are `PROBLEM` with the usual assertions. Events that
    are not conditions (`recent travel`) are not labelled.
24. Pregnancy is `PROBLEM` `present` when the note writes it (`pregnancy`, `pregnant`, `gestation` as
    a diagnosis). A gestational age read from a scan is `RESULT` under rule 13.

## Clarifications to rules 1-10 (2026-12-24, no change of meaning)

These say how rules 1-10 were applied when the gold batches were corrected.

- Rule 1: a component of a report is a test name. `WBC 12,500/mm³`, `Hb 10.6 g/dl`, `Cr 1.1 mg/dl`,
  `pus cells 20-25/hpf` are each `TEST` + `RESULT`, never one `RESULT` span.
- Rule 3: a value in brackets after a condition is still labelled: `CKD (eGFR 28 ml/min)` ->
  `eGFR` = `TEST`, `28 ml/min` = `RESULT`; `fever (101°F)` -> `101°F` = `RESULT`.
- Rule 4: a review interval is not `DURATION` (`r/v if no improvement x 1/7`). An interval between
  doses (`every 2 weeks`) is `FREQUENCY`. `as needed` and `as required` are `FREQUENCY`.
- Rule 5: `signs of dehydration` -> the span is `dehydration`.
- Rule 6: `h/o` of a chronic condition (asthma, diabetes, hypertension) is `present` unless the note
  says it has resolved.
- Rule 9: `systemic symptoms`, `systemic signs`, `neurological symptoms`, `hemorrhagic symptoms` and
  `TB symptoms` are unspecific and are not labelled. `lower urinary tract symptoms` (LUTS) is a named
  condition and is labelled.

## Attributes

Every `PROBLEM` carries `assertion`:

| Value | When | Example |
|---|---|---|
| `present` | Patient has it now | `c/o fever` |
| `absent` | Denied or ruled out | `no h/o chest pain`, `-ve for dengue`, `not a k/c/o DM` |
| `possible` | Suspected or differential | `? enteric fever`, `r/o malaria`, `likely viral` |
| `history` | Past, resolved | `h/o PTB 2015, completed ATT` |
| `family` | Belongs to a relative | `F/H/o DM in mother` |

Every `DRUG` carries `generic` (lower-case INN, combinations joined with ` + `), and `brand`
(`true` when written as a brand name).

Every abbreviation in the text that is in `lexicon/abbreviations.csv` is also recorded with its
expansion, so models can be evaluated on abbreviation expansion separately.

## File format

One JSON object per line (`.jsonl`):

```json
{
  "id": "acn-000123-v1",
  "source": "augmented_clinical_notes:123",
  "text": "55M k/c/o DM. c/o fever x 3 days. Adv: Tab. Dolo 650 TDS x 5 days",
  "entities": [
    {"start": 10, "end": 12, "label": "PROBLEM", "text": "DM", "assertion": "present"},
    {"start": 18, "end": 23, "label": "PROBLEM", "text": "fever", "assertion": "present"},
    {"start": 39, "end": 43, "label": "ROUTE", "text": "Tab."},
    {"start": 44, "end": 52, "label": "DRUG", "text": "Dolo 650", "generic": "paracetamol", "brand": true},
    {"start": 53, "end": 56, "label": "FREQUENCY", "text": "TDS"},
    {"start": 57, "end": 65, "label": "DURATION", "text": "x 5 days"}
  ]
}
```

`start`/`end` are character offsets into `text` (end exclusive), and `text[start:end]` must equal
the entity's `text`. `scripts/validate.py` checks this.

## Silver vs gold

- **Silver**: produced by `scripts/generate_notes.py`. Used for training only.
- **Gold**: a random subset of silver notes, reviewed by an AI (Claude) against these guidelines. Call it
  "AI-reviewed": no doctor or other person has reviewed it. A person's check of a sample, with agreement
  reported, is still open. Only gold is used for the test set.
- **Real-world test**: Eka Care's 288 de-identified prescriptions, annotated by hand with these
  same guidelines. Never used for training.
