"""Rule-based sanity check for prescriptions in generated notes.

Each DRUG entity is grouped with the ROUTE, STRENGTH, DOSE, FREQUENCY and DURATION entities on the
same line, and checked against lexicon/drug_rules.csv: allowed forms (no "Tab. ceftriaxone"),
per-dose and daily dose ranges, allowed frequencies, short courses of chronic drugs, and more than
one systemic antibiotic in a note. Drugs without a rule are reported as unchecked, not as errors.
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORMS = [  # (pattern on route/dose text, form)
    (r"\b(tab|cap|po|oral|orally)\b", "oral"),
    (r"\b(inj|iv|im|sc|infusion)\b", "injection"),
    (r"\b(syp|syr|susp|syrup|suspension|drops?)\b", "syrup"),
    (r"\b(mdi|inhaler|rotacaps?|puffs?|dpi)\b", "inhaler"),
    (r"\b(neb|nebuli[sz]ation|respules?)\b", "nebulisation"),
    (r"\b(cream|oint|ointment|gel|lotion)\b", "topical"),
    (r"\b(sachets?|powder)\b", "powder"),
    (r"\b(nasal|nostril)\b", "nasal"),
]
TIMES_PER_DAY = {"OD": 1, "BD": 2, "BID": 2, "TDS": 3, "TID": 3, "QID": 4, "HS": 1, "STAT": 1,
                 "WEEKLY": 1 / 7, "SOS": None, "PRN": None}
COUNT_WORDS = {"once": 1, "one": 1, "twice": 2, "two": 2, "thrice": 3, "three": 3, "four": 4}
# "twice daily", "3 times a day", "3x daily", "four times per day"
TIMES_DAILY = re.compile(r"\b(once|twice|thrice|(?:one|two|three|four|\d)\s*(?:times|x))\s*"
                         r"(?:a|per|every)?\s*(?:day|daily)\b")
UNIT_SCALE = {"g": ("mg", 1000), "mg": ("mg", 1), "mcg": ("mcg", 1), "µg": ("mcg", 1),
              "ug": ("mcg", 1), "iu": ("IU", 1), "k": ("IU", 1000), "ml": ("ml", 1)}
TO_MG = {"mcg": 0.001, "mg": 1}


def load_rules(path=ROOT / "lexicon" / "drug_rules.csv"):
    from clinicalm.notegen import norm_generic  # notegen imports this module
    rules = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            forms = {"topical" if x in ("cream", "gel") else x for x in r["forms"].split(";")}
            rules[norm_generic(r["generic"])] = {
                "forms": forms, "unit": r["unit"],
                "min": float(r["min_dose"]), "max": float(r["max_dose"]),
                "max_daily": float(r["max_daily"]) if r["max_daily"] else None,
                "freqs": {x.upper() for x in r["frequencies"].split(";")},
                "chronic": r["chronic"] == "yes", "antibiotic": r["antibiotic"] == "yes",
                # Below child_age: at most child_max per dose (0 = avoid in children).
                "child_age": float(r["child_age"]) if r.get("child_age") else None,
                "child_max": float(r["child_max_dose"]) if r.get("child_max_dose") else None}
    return rules


def strength_parts(text):
    """'160/4.5 mcg' -> [(160, 'mcg'), (4.5, 'mcg')]."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # "60,000 IU"
    # "160/4.5 mcg" is two components sharing one unit.
    text = re.sub(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*(mg|mcg|µg|ug)\b", r"\1 \3 + \2 \3", text)
    parts = []
    for num, u in re.findall(r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|ug|g|iu|k|ml)\b", text.lower()):
        base, scale = UNIT_SCALE[u]
        parts.append((float(num) * scale, base))
    return parts


def parse_strength(text):
    """'500 mg' -> (500, 'mg'); '500 mg + 125 mg' -> (625, 'mg'); '60K' -> (60000, 'IU')."""
    parts = strength_parts(text)
    if not parts or len({u for _, u in parts}) > 1:
        return None
    return sum(v for v, _ in parts), parts[0][1]


def convert(value, unit, target):
    if unit == target:
        return value
    if unit in TO_MG and target in TO_MG:
        return value * TO_MG[unit] / TO_MG[target]
    return None


def parse_frequency(text):
    t = text.upper().replace(" ", "")
    m = re.fullmatch(r"(\d)-(\d)-(\d)(?:-(\d))?", t)
    if m:
        n = sum(int(x or 0) for x in m.groups())
        return {1: "OD", 2: "BD", 3: "TDS", 4: "QID"}.get(n, "TDS"), n
    for key, n in TIMES_PER_DAY.items():
        if re.search(rf"\b{key}\b", t) or (key == "WEEKLY" and "WEEK" in t):
            return key, n
    m = TIMES_DAILY.search(text.lower())
    if m:
        word = re.sub(r"\s*(?:times|x)$", "", m.group(1))
        n = int(word) if word.isdigit() else COUNT_WORDS[word]
        return {1: "OD", 2: "BD", 3: "TDS", 4: "QID"}.get(n, f"{n} TIMES A DAY"), n
    if re.search(r"ONCE\s*A?\s*DAY|DAILY", text.upper()):
        return "OD", 1
    return None, None


def parse_days(text):
    t = text.lower()
    m = re.search(r"(\d+)\s*/\s*(52|12)", t)
    if m:
        return int(m.group(1)) * (7 if m.group(2) == "52" else 30)
    m = re.search(r"(\d+)\s*(d|day|days|w|wk|wks|week|weeks|m|mth|mths|month|months)\b", t)
    if m:
        n, u = int(m.group(1)), m.group(2)
        return n * (1 if u.startswith("d") else 7 if u.startswith("w") else 30)
    return None


def combination(text, ents, i):
    """How many drugs are joined up to ents[i]: 2 for the second drug of "budesonide + formoterol"."""
    n, cur = 1, ents[i]
    for f in reversed(ents[:i]):
        if f["label"] != "DRUG" or not re.fullmatch(r"\s*(?:[+/&-]|and)\s*", text[f["end"]:cur["start"]]):
            break
        n, cur = n + 1, f
    return n


def orders(rec):
    """Group each DRUG with the prescription entities on its line."""
    text, ents = rec["text"], sorted(rec["entities"], key=lambda e: e["start"])
    out = []
    for i, e in enumerate(ents):
        if e["label"] != "DRUG":
            continue
        line_start = text.rfind("\n", 0, e["start"]) + 1
        line_end = text.find("\n", e["end"])
        line_end = len(text) if line_end == -1 else line_end
        # Only the text since the previous entity, so another drug's route is not borrowed.
        prev_end = max([line_start] + [f["end"] for f in ents[:i] if f["end"] <= e["start"]])
        order = {"drug": e, "before": text[prev_end:e["start"]], "combo": combination(text, ents, i)}
        stop = line_end
        for j in range(i + 1, len(ents)):
            f = ents[j]
            if f["start"] >= line_end or f["label"] == "DRUG":
                stop = min(stop, f["start"])
                break
            # "... HS, Nasal fluticasone": a route touching the next drug is that drug's.
            nxt = ents[j + 1] if j + 1 < len(ents) else None
            if (f["label"] == "ROUTE" and nxt and nxt["label"] == "DRUG"
                    and not text[f["end"]:nxt["start"]].strip(" ")):
                continue
            order.setdefault(f["label"], f)
        order["after"] = text[e["end"]:stop]
        # A route written just before the drug ("Tab. Dolo 650") beats one found after it.
        prev = ents[i - 1] if i else None
        if prev and prev["label"] == "ROUTE" and prev["start"] >= line_start:
            if not text[prev["end"]:e["start"]].strip(" "):
                order["ROUTE"] = prev
            else:
                order.setdefault("ROUTE", prev)
        out.append(order)
    return out


def patient_age(text):
    """Age in years from the note's opening ("7M", "12 yr F", "4YF"), or None."""
    m = re.match(r"\W*(\d{1,3})\s*(?:y|yr|yrs|years?)?\s*(?:old)?\s*[/,-]?\s*(?:M|F|male|female)\b",
                 text, re.I)
    return int(m.group(1)) if m else None


def check(rec, rules):
    """Return (errors, unchecked drug names) for one record."""
    errors, unchecked, antibiotics = [], [], set()
    age = patient_age(rec["text"])
    for o in orders(rec):
        d = o["drug"]
        r = rules.get(d.get("generic"))
        if not r:
            unchecked.append(d["text"])
            continue
        name = d["text"]
        if r["antibiotic"]:
            antibiotics.add(d["generic"])
        child = age is not None and r["child_age"] is not None and age < r["child_age"]
        if child and r["child_max"] == 0:
            errors.append(f"{name}: avoid in a {age}-year-old")

        route_text = " ".join(o[k]["text"] for k in ("ROUTE", "DOSE") if k in o) or o["before"]
        forms = {form for pat, form in FORMS if re.search(pat, route_text.lower())}
        # "Oral ORS" or "lactulose PO" names the route; only "Tab." or "Cap." names a solid form.
        if r["forms"] & {"syrup", "powder"} and not re.search(r"\b(tab|cap)\b", route_text.lower()):
            forms.discard("oral")
        if forms and not forms & r["forms"]:
            errors.append(f"{name}: form {'/'.join(sorted(forms))} not available "
                          f"(allowed {'/'.join(sorted(r['forms']))})")

        per_dose = None
        # Weight-based doses ("10 mg/kg") are not checked.
        if "STRENGTH" in o and "/kg" not in o["STRENGTH"]["text"].lower():
            s = parse_strength(o["STRENGTH"]["text"])
            # "budesonide + formoterol 160/4.5 mcg": each drug has its own part of the strength.
            parts = strength_parts(o["STRENGTH"]["text"])
            if o["combo"] > 1 and len(parts) == o["combo"]:
                # Usually in the order the drugs are named, but "formoterol + budesonide 160/4.5"
                # also occurs, so take the last part that is within this drug's range.
                fits = [p for p in reversed(parts)
                        if (v := convert(*p, r["unit"])) is not None and r["min"] <= v <= r["max"]]
                s = fits[0] if fits else parts[-1]
            if s:
                per_dose = convert(*s, r["unit"])
                if per_dose is not None and child and r["child_max"]:
                    # Child doses are weight-based, so only the upper limit is checked.
                    if per_dose > r["child_max"]:
                        errors.append(f"{name}: {o['STRENGTH']['text']} too high for a {age}-year-old "
                                      f"(max {r['child_max']:g} {r['unit']})")
                elif per_dose is not None and not r["min"] <= per_dose <= r["max"]:
                    errors.append(f"{name}: {o['STRENGTH']['text']} outside "
                                  f"{r['min']:g}-{r['max']:g} {r['unit']} per dose")
            if per_dose is not None and "DOSE" in o:
                m = re.match(r"\s*(\d+(?:\.\d+)?|½)\s*(tab|cap|puff)", o["DOSE"]["text"].lower())
                if m:
                    per_dose *= 0.5 if m.group(1) == "½" else float(m.group(1))

        if "FREQUENCY" in o:
            key, n = parse_frequency(o["FREQUENCY"]["text"])
            key = "SOS" if key == "PRN" else key
            if key and key not in r["freqs"] and not (key == "HS" and "OD" in r["freqs"]):
                errors.append(f"{name}: frequency {o['FREQUENCY']['text']} unusual "
                              f"(expected {'/'.join(sorted(r['freqs']))})")
            if n and per_dose is not None and r["max_daily"] and per_dose * n > r["max_daily"] * 1.01:
                errors.append(f"{name}: {per_dose * n:g} {r['unit']}/day above max "
                              f"{r['max_daily']:g}")

        # Fall back to an untagged "x 5d" after the drug.
        dur = o["DURATION"]["text"] if "DURATION" in o else (
            re.search(r"\bx\s*\d[^,;|]*", o["after"]) or [""])[0]
        if r["chronic"] and dur:
            days = parse_days(dur)
            # Indian OPD often prescribes chronic drugs until the next review (1/52 or more).
            if days is not None and days < 7:
                errors.append(f"{name}: long-term drug given only for {dur.strip()}")

    if len(antibiotics) > 1:
        errors.append(f"more than one antibiotic: {', '.join(sorted(antibiotics))}")
    return errors, unchecked
