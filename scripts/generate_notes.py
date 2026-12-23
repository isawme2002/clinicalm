"""Generate Indian-style OPD notes with silver labels from Augmented Clinical Notes seed cases.

    .venv/bin/python scripts/generate_notes.py --n 24 --out data/generated/pilot.jsonl
    .venv/bin/python scripts/generate_notes.py --n 24 --model models/Qwen3-32B --4bit --out ...

The first form uses the small default model in Ollama (laptop); the second is the original
transformers setup on the RTX 5090 (on Windows, use .venv\\Scripts\\python.exe).

Each seed case's structured summary is given to a local LLM, which writes an Indian OPD note with
inline entity tags (docs/annotation_guidelines.md). Tags are parsed into spans, generic drug names
are swapped for Indian brands, and lexicon abbreviations are recorded.
"""
import argparse
import csv
import json
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from clinicalm.llm import DEFAULT_MODEL, ModelError, load_model  # noqa: E402
from clinicalm.notegen import (TagError, load_abbreviations, load_brands, parse_tagged,  # noqa: E402
                               swap_brands, to_record, validate)
from clinicalm.rxcheck import check, load_rules  # noqa: E402

SEEDS = ROOT / "data/raw/augmented_clinical_notes/augmented_notes_30K.jsonl"
CONDITIONS = ROOT / "lexicon/opd_conditions.csv"
CHRONIC = {"type 2 diabetes mellitus", "hypertension", "dyslipidaemia", "hypothyroidism",
           "stable angina / chronic CAD", "chronic kidney disease", "osteoarthritis knee",
           "bronchial asthma exacerbation", "COPD"}

# Small multilingual models sometimes slip into Chinese, Cyrillic or an Indian script mid-note.
FOREIGN = re.compile("[\u0400-\u04ff\u0600-\u06ff\u0900-\u0dff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")

PROMPT = """You are an experienced doctor in an Indian hospital OPD. Rewrite the case below as the \
short note an Indian doctor would write in the OPD register or on a prescription.

Style:
- Indian clinical shorthand: age/sex like "45F", c/o, h/o, k/c/o, no h/o, o/e, GC fair, PICCLE, \
CVS S1S2+, RS NVBS/BLAE, P/A soft, CNS NFND, Dx, Rx, Adv, r/v.
- Frequencies as OD, BD, TDS, HS, SOS or 1-0-1; durations as "x 5d", "x 1/52", "x 1/12".
- Indian units and tests (mg/dl, CBC, RFT, LFT, USG abdomen, 2D Echo).
- The patient is Indian. Do not write any names, places, dates or hospital names.
- Use generic drug names. Replace drugs not used in India with the usual Indian equivalent.
- {style}
- About {length} lines.

Tag every entity inline with exactly these tags (no nesting, no other tags):
<PROBLEM assertion="present|absent|possible|history|family">diagnosis, symptom or finding</PROBLEM>
<DRUG generic="lower-case generic name">drug as written</DRUG>
<STRENGTH>500 mg</STRENGTH> <DOSE>1 tab</DOSE> <FREQUENCY>BD</FREQUENCY> <ROUTE>Tab.</ROUTE> \
<DURATION>x 5d</DURATION>
<TEST>HbA1c</TEST> <RESULT>8.2%</RESULT> <PROCEDURE>PTCA</PROCEDURE>
Tagging rules:
- Tag only the entity word(s), never the shorthand before it: c/o <PROBLEM assertion="present">\
fever</PROBLEM>, not <PROBLEM>c/o fever</PROBLEM>.
- One entity per tag. Never put a list in one tag: tag "cough", "fever" and "vomiting" separately.
- Assertion: "present" for current problems AND for ongoing chronic diseases, even after k/c/o or \
h/o (k/c/o DM, h/o HTN on treatment are "present"). "history" only for problems that are over \
(h/o PTB treated in 2015). "absent" for denied findings ("no h/o ..."). "possible" for "?" or \
"r/o". "family" for relatives.
- Surgeries and procedures (CABG, PTCA, LSCS, cholecystectomy) use PROCEDURE, not PROBLEM.
- Tag a test and its result separately: <TEST>Hb</TEST> <RESULT>9.8 g/dl</RESULT>, never one \
inside the other.
- k/c/o is only for the patient's known diseases. Never use it for relatives, test results, \
pregnancy or past surgeries (write "h/o ... done in 2019" for those).
- The prescription must be clinically sensible for the diagnosis: correct doses, timing and \
duration, as an Indian doctor would actually prescribe.

Example:
52M k/c/o <PROBLEM assertion="present">T2DM</PROBLEM> on <DRUG generic="metformin">metformin</DRUG>
c/o <PROBLEM assertion="present">burning micturition</PROBLEM> x 4 days, no h/o \
<PROBLEM assertion="absent">fever</PROBLEM>
o/e GC fair, afebrile. P/A soft, NT.
<TEST>Urine R/E</TEST>: <RESULT>pus cells 15-20/hpf</RESULT>
Dx: <PROBLEM assertion="present">UTI</PROBLEM>
Rx: 1. <ROUTE>Tab.</ROUTE> <DRUG generic="nitrofurantoin">nitrofurantoin</DRUG> \
<STRENGTH>100 mg</STRENGTH> <FREQUENCY>BD</FREQUENCY> <DURATION>x 5d</DURATION>
Adv: plenty of oral fluids. r/v with <TEST>RBS</TEST> after 1/52.

Case:
{case}

Write only the tagged note."""

STYLES = [
    "Write it as an OPD case sheet with history, examination, Dx and Rx.",
    "Write it mainly as a prescription: one line of complaints, Dx, then a numbered Rx list and Adv.",
    "Write it as a brief discharge-summary style note: Dx, course in short, investigations, "
    "discharge Rx and follow-up.",
    "Write it as a quick OPD follow-up visit note referring back to the earlier problems.",
]


def compact(summary):
    """Drop empty fields so the prompt stays short."""
    if isinstance(summary, dict):
        out = {k: compact(v) for k, v in summary.items()}
        return {k: v for k, v in out.items() if v not in (None, "None", "", [], {})}
    if isinstance(summary, list):
        return [x for x in (compact(v) for v in summary) if x not in (None, "None", "", [], {})]
    return summary


def load_conditions():
    with open(CONDITIONS, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["weight"] = float(r["weight"])
        r["keywords"] = [k.strip().lower() for k in r["keywords"].split(";")]
    return rows


def scenario_seed(conds, rng):
    """Invent a common OPD presentation, weighted by how often it is seen in Indian OPDs."""
    c = rng.choices(conds, weights=[x["weight"] for x in conds])[0]
    age = rng.randint(int(c["age_min"]), int(c["age_max"]))
    sex = c["sex"] if c["sex"] in "MF" and rng.random() < 0.8 else rng.choice("MF")
    chronic = [x["condition"] for x in conds if x["condition"] in CHRONIC and x is not c]
    n_comorb = 0 if age < 35 else rng.choices([0, 1, 2], weights=[4, 4, 2])[0]
    visit = rng.choice(["new visit", "new visit", "follow-up visit"])
    # Ask for suspected and resolved problems some of the time, so all assertion types occur.
    extras = []
    if rng.random() < 0.4:
        extras.append("Mention one suspected differential diagnosis to rule out (with ? or r/o).")
    if rng.random() < 0.3:
        extras.append("Mention one resolved past illness or past surgery in the history section. It "
                      "must fit the patient's age and sex and must not contradict the main problem.")
    text = (f"{age}{sex}, {visit}. Main problem: {c['condition']}. "
            + (f"Other known conditions: {', '.join(rng.sample(chronic, n_comorb))}. " if n_comorb
               else "No other known illness. ")
            + f"Usual tests: {c['typical_tests']}. Usual treatment in India: {c['usual_rx']}. "
            "Invent realistic complaints, durations, examination findings and test values for "
            "this patient, and prescribe as per the usual treatment, adjusted to the patient. "
            + " ".join(extras)).strip()
    return "scenario", c["condition"], text


def case_seeds(conds, rng, n):
    """Case reports whose diagnosis is one of the common OPD conditions, shortest first."""
    pool = []
    with open(SEEDS, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            try:
                s = json.loads(r["summary"]) if isinstance(r["summary"], str) else r["summary"]
            except json.JSONDecodeError:
                continue  # a few summaries are malformed
            if not isinstance(s, dict):
                continue
            dx = " ".join([str(s.get("visit motivation", ""))] +
                          [str(t.get("condition", "")) for t in s.get("diagnosis tests") or []
                           if isinstance(t, dict)]).lower()
            hit = next((c for c in conds if any(k in dx for k in c["keywords"])), None)
            size = len(json.dumps(compact(s)))
            if hit and size < 2500 and s.get("treatments"):
                pool.append((r["idx"], s))
    rng.shuffle(pool)
    return [("case", idx, json.dumps(compact(s), indent=1)) for idx, s in pool[:n]]


def pick_seeds(n, frac_scenario, rng):
    conds = load_conditions()
    n_scen = round(n * frac_scenario)
    seeds = [scenario_seed(conds, rng) for _ in range(n_scen)] + case_seeds(conds, rng, n - n_scen)
    rng.shuffle(seeds)
    return seeds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--out", default="data/generated/pilot.jsonl")
    ap.add_argument("--model", default=DEFAULT_MODEL,
                    help="Ollama model tag, or a local transformers model folder such as models/Qwen3-32B")
    ap.add_argument("--backend", choices=["auto", "ollama", "hf"], default="auto")
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--4bit", dest="four_bit", action="store_true",
                    help="load the model in 4-bit (needed for 32B models on one 32 GB GPU)")
    ap.add_argument("--scenario-frac", type=float, default=0.9,
                    help="share of seeds invented from common OPD conditions; the rest are case reports")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    brands, abbrs = load_brands(), load_abbreviations()
    seeds = pick_seeds(args.n, args.scenario_frac, rng)

    try:
        llm = load_model(args.model, args.four_bit, args.backend, args.seed)
    except ModelError as e:
        sys.exit(str(e))
    rules = load_rules()

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    ok = failed = rx_failed = 0
    t0 = time.time()
    with open(out, "w", encoding="utf-8") as fo, \
            open(out.with_suffix(".rejects.jsonl"), "w", encoding="utf-8") as fr:
        for b in range(0, len(seeds), args.batch):
            batch = seeds[b:b + args.batch]
            # Scenarios already say whether it is a follow-up, so they skip the follow-up style.
            meta = [(rng.choice(STYLES[:3] if kind == "scenario" else STYLES), rng.choice([8, 12, 18]))
                    for kind, _, _ in batch]
            prompts = [PROMPT.format(style=st, length=ln, case=case)
                       for (_, _, case), (st, ln) in zip(batch, meta)]
            for j, ((kind, key, _), (st, _), tagged) in enumerate(
                    zip(batch, meta, llm.generate(prompts))):
                n_done = b + j
                rid, src = ((f"scn-{args.seed}-{n_done:05d}", f"scenario:{key}") if kind == "scenario"
                            else (f"acn-{key}-v1", f"augmented_clinical_notes:{key}"))
                try:
                    if FOREIGN.search(tagged):
                        raise TagError("non-English script in the note")
                    rec = to_record(swap_brands(parse_tagged(tagged), brands, rng), abbrs)
                    errs = validate(rec)
                    if errs:
                        raise TagError("; ".join(errs))
                except TagError as e:
                    failed += 1
                    fr.write(json.dumps({"source": src, "error": str(e), "tagged": tagged}) + "\n")
                    continue
                rx_errors, unchecked = check(rec, rules)
                if rx_errors:
                    rx_failed += 1
                    fr.write(json.dumps({"source": src, "error": "rx: " + "; ".join(rx_errors),
                                         "tagged": tagged}) + "\n")
                    continue
                ok += 1
                rec = {"id": rid, "source": src, "style": st, "model": llm.name, **rec,
                       "rx_unchecked": unchecked, "tagged": tagged}
                fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fo.flush()  # a crash in a long run loses nothing already written
            fr.flush()
            done = b + len(batch)
            eta = (time.time() - t0) / done * (len(seeds) - done) / 60
            print(f"{done}/{len(seeds)} done, {ok} ok, {failed} bad tags, "
                  f"{rx_failed} bad prescriptions, ~{eta:.0f} min left", flush=True)
    minutes = (time.time() - t0) / 60
    speed = getattr(llm, "tokens", 0) / getattr(llm, "seconds", 1) if getattr(llm, "seconds", 0) else 0
    print(f"{llm.name}: {ok}/{len(seeds)} accepted in {minutes:.1f} min "
          f"({minutes * 60 / max(len(seeds), 1):.0f} s/note"
          + (f", {speed:.1f} tokens/s)" if speed else ")"), flush=True)


if __name__ == "__main__":
    main()
