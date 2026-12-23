"""Turn LLM-written tagged notes into labelled records (see docs/annotation_guidelines.md).

The LLM writes a note with inline tags, e.g.
    c/o <PROBLEM assertion="present">fever</PROBLEM> x 3 days.
    Rx: <ROUTE>Tab.</ROUTE> <DRUG generic="paracetamol">paracetamol</DRUG> <FREQUENCY>TDS</FREQUENCY>
This module parses the tags into character spans, swaps generic drug names for Indian brands
(keeping the generic as the label), and records lexicon abbreviations found in the text.
"""
import csv
import random
import re
from pathlib import Path

from clinicalm.rxcheck import FORMS

ROOT = Path(__file__).resolve().parent.parent
LABELS = {"PROBLEM", "DRUG", "STRENGTH", "DOSE", "FREQUENCY", "ROUTE", "DURATION",
          "TEST", "RESULT", "PROCEDURE"}
ASSERTIONS = {"present", "absent", "possible", "history", "family"}
TAG = re.compile(r"<(/?)([A-Z_]+)((?:\s+\w+=\"[^\"]*\")*)\s*>")
ATTR = re.compile(r"(\w+)=\"([^\"]*)\"")
SYNONYMS = {"acetaminophen": "paracetamol", "salbutamol sulfate": "salbutamol",
            "albuterol": "salbutamol", "frusemide": "furosemide", "glyceryl trinitrate": "nitroglycerin",
            "amoxicillin-clavulanate": "amoxicillin + clavulanic acid",
            "amoxicillin/clavulanate": "amoxicillin + clavulanic acid",
            "co-amoxiclav": "amoxicillin + clavulanic acid", "levothyroxine sodium": "levothyroxine",
            "metformin hydrochloride": "metformin", "vitamin d3": "cholecalciferol",
            "ors": "oral rehydration salts", "valaciclovir": "valacyclovir",
            "aciclovir": "acyclovir", "phenytoin sodium": "phenytoin",
            "hrze": "ethambutol + isoniazid + pyrazinamide + rifampicin",
            "4fdc": "ethambutol + isoniazid + pyrazinamide + rifampicin",
            "inh": "isoniazid", "rifampin": "rifampicin"}
# brands.csv form -> the route group used in rxcheck.FORMS
BRAND_FORM = {"tablet": "oral", "capsule": "oral", "syrup": "syrup", "injection": "injection",
              "inhaler": "inhaler", "respules": "nebulisation", "cream": "topical",
              "ointment": "topical", "gel": "topical", "solution": "topical", "powder": "powder"}


class TagError(ValueError):
    pass


def norm_generic(g):
    """Lower-case generic name; combinations as sorted components joined by " + "."""
    g = re.sub(r"\s+", " ", g.strip().lower())
    if g in SYNONYMS:
        return SYNONYMS[g]
    parts = [p.strip() for p in re.split(r"\s*\+\s*|\s*/\s*|\s+and\s+|(?<=[a-z])-(?=[a-z]{3})", g)]
    parts = [SYNONYMS.get(p, p) for p in parts if p]
    return " + ".join(sorted(parts)) if len(parts) > 1 else parts[0] if parts else g


def load_brands(path=ROOT / "lexicon" / "brands.csv"):
    """generic -> list of brand rows."""
    by_generic = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            by_generic.setdefault(norm_generic(row["generic"]), []).append(row)
    return by_generic


def load_abbreviations(path=ROOT / "lexicon" / "abbreviations.csv"):
    with open(path, encoding="utf-8") as f:
        # Skip context-only entries ("RA (dx)") and single letters (T, M, F), which match too much.
        rows = [r for r in csv.DictReader(f) if " (" not in r["abbr"] and len(r["abbr"]) > 1]
    # Longest first so "k/c/o" wins over "c/o".
    rows.sort(key=lambda r: -len(r["abbr"]))
    return rows


def parse_tagged(tagged):
    """Return a list of segments: (text, None) for plain text, (text, attrs) for an entity."""
    segs, pos, open_tag = [], 0, None
    for m in TAG.finditer(tagged):
        closing, label, attrs = m.group(1) == "/", m.group(2), dict(ATTR.findall(m.group(3)))
        if label not in LABELS:
            raise TagError(f"unknown label {label}")
        chunk = tagged[pos:m.start()]
        if not closing:
            if open_tag:
                raise TagError(f"nested <{label}> inside <{open_tag['label']}>")
            if chunk:
                segs.append((chunk, None))
            open_tag = {"label": label, **attrs}
        else:
            if not open_tag or open_tag["label"] != label:
                raise TagError(f"unexpected </{label}>")
            if not chunk.strip():
                raise TagError(f"empty <{label}>")
            segs.append((chunk, open_tag))
            open_tag = None
        pos = m.end()
    if open_tag:
        raise TagError(f"unclosed <{open_tag['label']}>")
    if tagged[pos:]:
        segs.append((tagged[pos:], None))
    segs = split_lists(segs)
    for text, ent in segs:
        if ent is None and re.search(r"</?[A-Za-z]+[ >]", text):
            raise TagError("stray markup in text")
        if ent and ent["label"] == "PROBLEM" and ent.get("assertion") not in ASSERTIONS:
            raise TagError(f"bad assertion {ent.get('assertion')!r} on {text!r}")
        if ent and ent["label"] == "DRUG" and not ent.get("generic"):
            raise TagError(f"DRUG {text!r} has no generic")
    return segs


def split_lists(segs):
    """Split one PROBLEM tag around a list ("cough, nausea, fever") into one entity per item."""
    out = []
    for text, ent in segs:
        if not ent or ent["label"] != "PROBLEM" or "," not in text:
            out.append((text, ent))
            continue
        parts = re.split(r"(,\s*(?:and\s+)?)", text)
        for i, part in enumerate(parts):
            if part:
                out.append((part, ent if i % 2 == 0 and part.strip() else None))
    return out


def swap_brands(segs, brands, rng, p=0.7):
    """Replace generic drug names with an Indian brand with probability p."""
    out = list(segs)
    for i, (text, ent) in enumerate(out):
        if not ent or ent["label"] != "DRUG":
            continue
        g = norm_generic(ent["generic"])
        ent = {**ent, "generic": g, "brand": False}
        out[i] = (text, ent)
        options = brands.get(g)
        if not options or rng.random() > p:
            continue
        # If the note already gives a strength right after the drug, avoid brands that
        # carry their own strength ("Dolo 650 650 mg").
        nxt = out[i + 2] if i + 2 < len(out) else None
        strength_follows = (nxt and nxt[1] and nxt[1]["label"] == "STRENGTH"
                            and out[i + 1][1] is None and not out[i + 1][0].strip())
        # Keep the brand's form consistent with a route written on the same line ("Tab." vs respules).
        line = "".join(t for t, _ in out[max(0, i - 4):i]).rsplit("\n", 1)[-1]
        line += "".join(t for t, _ in out[i + 1:i + 8]).split("\n", 1)[0]
        written = {form for pat, form in FORMS if re.search(pat, line.lower())}
        if written:
            options = [b for b in options if BRAND_FORM.get(b["form"]) in written]
            if not options:
                continue
        if strength_follows:
            options = [b for b in options if not re.search(r"\d", b["brand"])]
            if not options:
                continue
        out[i] = (rng.choice(options)["brand"], {**ent, "brand": True})
    return out


def to_record(segs, abbreviations):
    text, entities = "", []
    for chunk, ent in segs:
        if ent:
            # Keep surrounding whitespace outside the span.
            lead = len(chunk) - len(chunk.lstrip())
            core = chunk.strip()
            start = len(text) + lead
            e = {"start": start, "end": start + len(core), "text": core, **ent}
            entities.append(e)
        text += chunk
    abbrs, taken = [], set()
    for a in abbreviations:
        pat = re.compile(r"(?<![\w/])" + re.escape(a["abbr"]) + r"(?![\w/])")
        for m in pat.finditer(text):
            if taken.isdisjoint(range(m.start(), m.end())):
                taken.update(range(m.start(), m.end()))
                abbrs.append({"start": m.start(), "end": m.end(), "abbr": a["abbr"],
                              "expansion": a["expansion"]})
    abbrs.sort(key=lambda x: x["start"])
    return {"text": text, "entities": entities, "abbreviations": abbrs}


def validate(rec):
    """Return a list of problems with a record (empty when it is fine)."""
    errs = []
    for e in rec["entities"]:
        if rec["text"][e["start"]:e["end"]] != e["text"]:
            errs.append(f"offset mismatch for {e['text']!r}")
        if e["label"] not in LABELS:
            errs.append(f"bad label {e['label']}")
    spans = sorted((e["start"], e["end"]) for e in rec["entities"])
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        errs.append("overlapping entities")
    return errs
