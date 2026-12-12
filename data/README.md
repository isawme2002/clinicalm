# ClinicaLM data

## raw/

| Folder | Source | Licence | Notes |
|---|---|---|---|
| `mendeley_indian_notes/` | Mendeley Data, DOI 10.17632/nn5r5htbpx.1 | CC BY 4.0 | 10,000 synthetic Indian-format discharge summaries (template-generated) |
| `augmented_clinical_notes/` | Hugging Face `AGBonnet/augmented-clinical-notes` | MIT | 30,000 notes from PMC-Patients case reports, with GPT-4 structured JSON summaries |
| `asclepius/` | Hugging Face `starmpcc/Asclepius-Synthetic-Clinical-Notes` | CC BY-NC-SA 4.0 (non-commercial) | 158K instruction pairs over synthetic notes, incl. NER and abbreviation expansion tasks |

## Findings: Mendeley Indian notes (explored 29 Oct 2026)

Useful for Indian document *layout* (UHID, PICCKLE exam, Kuppuswamy scale, Hinglish advice lines),
but too templated to train or evaluate entity extraction on:

- Only 10 distinct diagnoses (2 per specialty), 60 distinct HPI texts, 60 hospital courses.
- Only 4 distinct medication lines, all generic names (no Indian brands such as Dolo, Pan 40, Telma).
- No clinician shorthand: c/o, h/o, k/c/o, o/e, BD, SOS appear 0 times. Only OD, TDS, HS occur.
- Only 11 distinct Hinglish lines; some contradict the text ("Improved. koi improvement nahi hai.").
- Inconsistencies: "Baby" patients aged 68, oncology consultants labelled "Cardiac Surgeon".
- Uses names of real, well-known Indian doctors as consultants.
- ICD codes are ICD-10-CM style (I48.91, K29.00), not WHO ICD-10 as used in India.

## Findings: Augmented Clinical Notes

- 30,000 real published case reports (median 463 words), each with a structured JSON summary
  (visit motivation, history, symptoms, examinations, diagnosis tests, treatments, discharge).
- 447 notes mention India.
- Best use: seed cases. Rewrite each case as an Indian-style OPD note or prescription, and the
  JSON summary gives the entity labels for free.

## Findings: Asclepius

- 158,114 GPT-3.5 instruction pairs, about 20K each for NER, abbreviation expansion, relation
  extraction, QA, summarisation, temporal extraction, coreference and paraphrasing.
- Labels are machine-generated and sometimes wrong (an abbreviation example expands "SOEB"
  incorrectly), so use only for pre-training or instruction tuning, never as gold test data.
- Licence is non-commercial: fine for the thesis, not for a commercial product.

## Not downloaded yet (needs Ayyas's own accounts)

- Eka Care datasets (gated on Hugging Face): `ekacare/medical_records_parsing_validation_set`
  (288 real de-identified Indian prescriptions and lab reports), `ekacare/clinical_note_generation_dataset`,
  `ekacare/indian_drug_mcqa`, `ekacare/BODHI-M`.
- SNOMED CT and Common Drug Codes for India: register through NRCeS / MLDS.
- A-Z Medicine Dataset of India (Kaggle account needed).

## Environment note

scispaCy 0.6.2 needs numpy < 2, so the env pins numpy 1.26.4, pandas 2.2.3, spaCy 3.8, thinc 8.3.

Conclusion: the Indian-shorthand training corpus has to be generated (abbreviation lexicon + CDCI
brand names + varied diagnoses), and this dataset is at most a layout template and a negative
example in the thesis.
