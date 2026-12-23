"""Lexicon/regex tagger for prescription lines in free text (demo and a simple baseline).

It finds drugs (Indian brands from lexicon/brands.csv and generic names from lexicon/drug_rules.csv),
the strength, dose, frequency, route and duration around them, and lexicon abbreviations, and returns
a record in the same format as the silver data, so rxcheck.check() can run on typed text.
It does not find problems, tests or assertions: that is the job of the trained NER model.
"""
import csv
import re

from clinicalm.notegen import ROOT, SYNONYMS, load_abbreviations, norm_generic

ROUTE = r"(?:Tab|Cap|Syp|Syr|Inj|Susp|Oint|Neb|Gel|Lot)\.?|(?:tablet|capsule|syrup|injection|ointment|" \
        r"cream|drops?|inhaler|respules?|sachet|IV|IM|SC|PO)"
STRENGTH = r"\d+(?:[.,]\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?\s*(?:mg|mcg|µg|g|IU|K|ml)\b(?:\s*\+\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g))?"
DOSE = r"(?:\d+(?:\.\d+)?|½)\s*(?:tabs?|caps?|puffs?|ml|drops?|sachets?)\b"
FREQ = r"\d-\d-\d(?:-\d)?|\b(?:once|twice|thrice|(?:one|two|three|four|\d)\s*(?:times|x))\s*" \
       r"(?:a\s+|per\s+|every\s+)?(?:day|daily)\b|\b(?:OD|BD|BID|TDS|TID|QID|HS|SOS|STAT|PRN|once\s+(?:a\s+)?(?:day|daily|weekly)|weekly|daily)\b"
DURATION = r"(?:x|for)\s*\d+\s*(?:/\s*(?:7|52|12)|d|days?|w|wks?|weeks?|m|months?)\b"


def _lexicon():
    names = {}  # lower-case name -> (display generic, is_brand, brand strength)
    with open(ROOT / "lexicon" / "drug_rules.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            g = norm_generic(r["generic"])
            if " + " not in g:
                names[g] = (g, False, None)
    for syn, g in SYNONYMS.items():
        names.setdefault(syn, (norm_generic(g), False, None))
    with open(ROOT / "lexicon" / "brands.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            names[r["brand"].lower()] = (norm_generic(r["generic"]), True, r["strength"] or None)
            # "Montair 10" is often written "Montair"; the bare name carries no strength.
            bare = re.sub(r"\s+\d+(?:\.\d+)?$", "", r["brand"]).lower()
            if bare != r["brand"].lower() and len(bare) > 3:
                names.setdefault(bare, (norm_generic(r["generic"]), True, None))
    # Longest first, so "Dolo 650" wins over a shorter overlapping name.
    keys = sorted(names, key=len, reverse=True)
    pat = re.compile(r"(?<![\w-])(" + "|".join(re.escape(k) for k in keys) + r")(?![\w-])", re.I)
    return names, pat


NAMES, DRUG_PAT = _lexicon()
ABBRS = load_abbreviations()


def tag(text):
    ents, taken = [], set()

    def add(start, end, label, **attrs):
        if taken.isdisjoint(range(start, end)):
            taken.update(range(start, end))
            ents.append({"start": start, "end": end, "text": text[start:end], "label": label, **attrs})
            return True
        return False

    for m in DRUG_PAT.finditer(text):
        generic, brand, strength = NAMES[m.group(1).lower()]
        add(m.start(), m.end(), "DRUG", generic=generic, brand=brand)
    drugs = sorted(e for e in ((d["start"], d["end"]) for d in ents))
    # Attributes are looked for only on lines that hold a drug.
    for line in re.finditer(r"[^\n]+", text):
        if not any(line.start() <= s < line.end() for s, _ in drugs):
            continue
        for label, pat in (("DURATION", DURATION), ("DOSE", DOSE), ("STRENGTH", STRENGTH),
                           ("FREQUENCY", FREQ), ("ROUTE", ROUTE)):
            for m in re.finditer(pat, line.group(0), re.I if label != "ROUTE" else 0):
                add(line.start() + m.start(), line.start() + m.end(), label)
    # A brand that carries its strength ("Dolo 650") with no written strength after it.
    ents.sort(key=lambda e: e["start"])
    for i, e in enumerate(ents):
        if e["label"] == "DRUG" and e["brand"]:
            row = NAMES[e["text"].lower()]
            nxt = next((f for f in ents[i + 1:] if f["label"] in ("DRUG", "STRENGTH")), None)
            if row[2] and not (nxt and nxt["label"] == "STRENGTH"
                               and "\n" not in text[e["end"]:nxt["start"]]):
                e["implied_strength"] = row[2]
    abbrs, used = [], set()
    for a in ABBRS:
        for m in re.finditer(r"(?<![\w/])" + re.escape(a["abbr"]) + r"(?![\w/])", text):
            if used.isdisjoint(range(m.start(), m.end())):
                used.update(range(m.start(), m.end()))
                abbrs.append({"start": m.start(), "end": m.end(), "abbr": a["abbr"],
                              "expansion": a["expansion"]})
    abbrs.sort(key=lambda x: x["start"])
    return {"text": text, "entities": ents, "abbreviations": abbrs}


def for_checker(rec):
    """Copy of rec where a brand's own strength ("Dolo 650") becomes a zero-width STRENGTH entity."""
    ents = []
    for e in rec["entities"]:
        ents.append(e)
        if e.get("implied_strength"):
            ents.append({"start": e["end"], "end": e["end"], "text": e["implied_strength"],
                         "label": "STRENGTH"})
    return {**rec, "entities": sorted(ents, key=lambda e: (e["start"], e["end"]))}
