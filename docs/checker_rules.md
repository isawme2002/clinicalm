# Prescription checker: rule changes for silver_v1.1

No doctor is involved in this project, so a dose rule is changed only where a published label or
guidance supports it. Changed on 2026-12-23. Counts are silver_v1 rejects that now pass (75 in all).

## Parsing faults fixed (no dose limit changed)

| Fault | Fix | Notes recovered |
|---|---|---|
| In "budesonide + formoterol 160/4.5 mcg", formoterol was given the whole 164.5 mcg | Each drug of a combination takes its own part of the strength (also "iron + folic acid 100 mg + 5 mg") | 15 |
| "Oral ORS" and "lactulose 15 ml PO" were read as a tablet form | "oral" or "PO" names the route for syrups and powders; "Tab." and "Cap." are still rejected | 14 |
| A drug could take the next drug's route ("Tab. montelukast ..., Nasal fluticasone") | A route written just before a drug belongs to that drug | 7 |
| "twice daily" and "3 times daily" were read as once daily | Counts in words and figures are read | 1 |

## Dose table (`lexicon/drug_rules.csv`)

| Drug | Change | Source | Notes recovered |
|---|---|---|---|
| Drotaverine | BD allowed | [No-Spa SmPC, Romania](https://anm.ro/_/_RCP/RCP_5578_30.04.13.pdf): adults 120-240 mg a day in 2-3 doses | 16 |
| Folic acid | weekly allowed | [NHS SPS](https://www.sps.nhs.uk/articles/using-folic-acid-with-methotrexate-in-rheumatoid-arthritis/): 5 mg once weekly with methotrexate | 10 |
| Cinnarizine | minimum dose 25 → 15 mg | [Stugeron 15 SmPC](https://www.medicines.org.uk/emc/product/371/smpc): 15 mg every 8 hours (travel sickness) | 10 |
| Cephalexin | BD allowed | [US label](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=6ce11859-aa21-4b3f-bd59-3cd26deca82b): 500 mg every 12 hours | 2 |

The checker cannot tie a frequency to a strength or an indication, so these are slightly looser
than the labels: drotaverine 40 mg BD is under the label's daily range, and cephalexin 250 mg BD
would pass.

## Left as they were: limit unclear

Counts are rejected notes in silver_v1.1.

| Case | Notes | Why unclear |
|---|---|---|
| Ferrous ascorbate 300 mg (limit 200) | 31 | 300 mg may mean the salt or elemental iron |
| Isosorbide dinitrate 20 mg SOS (limit 10) | 14 | 20 mg is a usual regular oral dose, but unusual "as needed" |
| Metronidazole BD (rule: TDS) | 12 | BD is used for some conditions, and the checker does not know the indication |
| Methylcobalamin 5 mg (limit 1.5 mg) | 6 | No limit checked yet |
| More than one antibiotic | 5 | Some pairs are reasonable in practice |
| Levocetirizine 5 mg at 10-11 years (limit 2.5) | 2 | Labels differ between countries |

## Left as they were: the note is wrong

TB drugs written without a tablet count (underdose as written), long-term drugs given for 5 days,
adult doses for children, and "Tab." on lactulose, ORS or ceftriaxone.
