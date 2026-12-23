"""Apply the written gold-label rules to silver training labels.

The rules are those of `docs/annotation_guidelines.md`, including the frozen rules 1-10. The word lists below come from those rules and from the strings of the silver *training*
notes. Nothing here was taken from the gold notes or from a model's mistakes on them.

This is pattern matching, not a second review: it applies the rules where a pattern can find them
and leaves the rest as the generator labelled it.
"""
import re

# Terms labelled at least this often in the training notes are looked for in every note.
MIN_TEST_COUNT = 5
MIN_PROBLEM_COUNT = 10
# Common words that are a problem in one place and not in another.
NOT_EVERYWHERE = {"frequency", "smoking", "alcohol"}


def _rx(pattern):
    return re.compile(pattern, re.IGNORECASE)


# Rule 1: named diseases and abnormalities that a test or examination can report.
_MOD = (r"(?:mild|moderate|severe|marked|early|acute|chronic|old|new|large|small|multiple|few|"
        r"bilateral|right|left|upper|lower|diffuse|focal|coarse|patchy|significant|"
        r"microcytic|hypochromic|normocytic|iron[- ]deficiency|macrocytic|"
        r"pleural|pericardial|intracranial|subarachnoid|subdural|cerebral|perilesional|"
        r"renal|ureteric|prostatic|ovarian|gastric|rectal|ileal|endobronchial|pulmonary|"
        r"lobe|lobar|zone|interstitial|wall motion|bladder wall|meningeal|dural|bony|"
        r"ischa?emic|degenerative|osteoarthritic|osteoarthritis|epileptiform|interictal|"
        r"metabolic|thyroid|ventricular|atrial|peribronchial|endometrial)")
_HEAD = (r"(?:st(?:-t)? (?:depression|changes?|elevation)|old mi changes|"
         r"ischa?emic changes|osteoarthritic changes|osteoarthritis changes|degenerative changes|"
         r"degenerative disc disease|joint space narrowing|osteophyte formation|osteophytes?|"
         r"osteoarthritis|oa changes|epileptiform discharges|polycystic ovaries|pco morphology|"
         r"pcos|pneumonia|consolidation|infiltrat(?:e|es|ion)|effusion|opacit(?:y|ies)|"
         r"cardiomegaly|hyperinflation|collapse|tuberculosis|calcul(?:us|i)|cysts?|polyps?|"
         r"masse?s?|lesions?|tumou?r|carcinoma|adenocarcinoma|sarcoma|leiomyosarcoma|granuloma|"
         r"lipoma|metasta(?:sis|ses)|an(?:a)?emia|hypertrophy|lvh|lbbb|rbbb|fractures?|"
         r"aneurysms?|h(?:a)?emorrhages?|h(?:a)?ematoma|(?:o)?edema|thrombosis|stenosis|"
         r"hydronephrosis|tachycardia|bradycardia|hypokal(?:a)?emia|hypomagnes(?:a)?emia|"
         r"leu[ck]ocytosis|leu[ck]openia|thrombocytopenia|proteinuria|albuminuria|h(?:a)?ematuria|"
         r"eosinophilia|hydrops|ascites|tamponade|enlargement|dilatation|herniation|"
         r"(?:wall )?thickening|spondylolisthesis|lordosis|plasmacytosis|prolonged qt|u-waves|mitral regurgitation|"
         r"severe tr|mild mr|free fluid|mass effect)")
FINDING = _rx(rf"(?<![\w-])(?:{_MOD}[ -])*{_HEAD}(?![\w-])")

# Rules 2 and 3: examination findings. Shorthand such as NT, PICCLE and "non-tender" is left alone.
EXAM = _rx(
    r"(?<![\w-])(?:pedal o?edema|peripheral o?edema|o?edema|pallor|icterus|cyanosis|clubbing|"
    r"(?:cervical )?lymphadenopathy|(?:systolic |diastolic )?murmurs?|hepatosplenomegaly|"
    r"hepatomegaly|splenomegaly|organomegaly|exudates?|(?:coarse )?crepitations|crackles|"
    r"wheez(?:e|ing)|rhonchi|tenderness|tender|swollen|swelling|redness|erythematous|erythema|"
    r"congested|crepitus|jvp raised|raised jvp|s3 gallop|(?:focal )?(?:neurological )?deficits?|"
    r"corneal involvement|dehydration|guarding)(?![\w-])")

# Rule 2: things that the notes often rule out without the generator marking them.
RULED_OUT = _rx(
    r"(?<![\w-])(?:fever|cough|vomiting|rash|chills|free fluid|jaundice|discharge|mr|goit(?:re|er)|"
    r"gallstones|trauma|blood in stools?|(?:per-rectal )?bleeding|weight loss|photophobia|"
    r"nuchal rigidity|respiratory distress|pyuria|deformit(?:y|ies)|exophthalmos)(?![\w-])")

# Rule 10.
SURGERY = _rx(
    r"(?<![\w-])(?:(?:laparoscopic|open|total|partial|radical|right|left|bilateral|emergency) )*"
    r"(?:[a-z-]+(?:ectomy|otomy|ostomy|plasty|rraphy|pexy)|lscs|cabg|ptca|"
    r"(?:knee|hip|valve) replacement|(?:hernia|gallbladder|gallstone|cataract|acl) "
    r"(?:repair|surgery|removal))(?![\w-])")
DIAGNOSTIC = _rx(r"\b(?:echo|ecg|eeg|usg|mri|ct|x-ray|colonoscopy|bronchoscopy|ugie|endoscopy|"
                 r"angiograph?y|angiogram|hsg|24-hr urine)\b")
NOT_PROCEDURE = {"psychiatry", "ent", "oncology", "medical oncology", "radiation oncology",
                 "neurology consultation", "infectious disease", "follow-up", "foreign hospital",
                 "cardiac evaluation", "emergency imaging"}
NOT_PROCEDURE_BUT_PROBLEM = {"mi", "gunshot wound"}

# Rule 7 (drug classes and things that are not drugs) and rule 9 (unspecific words).
DRUG_CLASSES = {"nsaids", "nsaid", "antibiotics", "analgesics", "steroids", "antihistamines",
                "statins", "antihypertensives", "glp-1 ra", "alcohol", "salt"}
UNSPECIFIC = {"symptoms", "symptom", "chronic illness", "chronic disease", "any chronic disease",
              "any chronic illness", "chronic condition", "chronic conditions", "red flags",
              "red flag signs", "any", "warning signs", "danger signs", "side effects", "complications",
              "systemic signs", "systemic symptoms", "comorbidities", "other complaints"}
ONGOING = {"htn", "hypertension", "dm", "t2dm", "diabetes", "diabetes mellitus", "asthma",
           "bronchial asthma", "copd", "ckd", "chronic kidney disease", "hypothyroidism", "cad"}

# "In a list of values, mark each test name TEST and each value RESULT."
_ANALYTE = (r"(?:hb|ha?emoglobin|tlc|wbc|platelet count|platelets|plt|neutrophils|eosinophils|"
            r"lymphocytes|tc|ldl-c|ldl|hdl|tg|trig|triglycerides|cholesterol|serum creatinine|"
            r"creatinine|serum cr|scr|cr|bun|urea|rbs|random blood sugar|fbs|fasting glucose|ppbs|hba1c|"
            r"na\+?|k\+|tsh|esr|crp|sgot|sgpt|alt|ast|alp|egfr|pvr|lvef|ef|ejection fraction|"
            r"fev1/fvc(?: ratio)?|fev1|fvc|dlco|mcv|serum ferritin|csf pressure)")
_UNIT = (r"(?:\s*(?:x\s*10(?:\^\d+|[⁰-⁹³]+)?(?:/[µu]?l)?|lakhs?|lacs?|k(?=/)|% predicted|%|mg/dl|"
         r"g/dl|g/l|mmol/l|ml/min(?:/1\.73 ?m²)?|[uµm]c?iu/ml|miu/l|u/l|iu/l|ng/ml|mm/hr|mmh[₂2]o|"
         r"/cu ?mm|/cumm|/cmm|/mm³|/[µu]l|/l|fl|ml|meq/l))*")
PAIR = _rx(rf"(?<![\w/-])(?P<test>{_ANALYTE})(?![\w/-])\s*[:=]?\s*"
           rf"(?P<value>(?:[<>]\s*)?\d[\d,.]*(?<![,.])(?:\s*[-–]\s*\d[\d,.]*(?<![,.]))?{_UNIT}"
           rf"|(?:normal|elevated|raised|low|positive|negative)\b)")
# Rule 3: vital signs with values.
VITAL = _rx(r"(?<![\w/-])(?P<test>bp|spo2|spo₂|pulse|pr|hr|rr|temp|bmi|t)(?![\w/-])\s*[:=]?\s*"
            r"(?P<value>\d{2,3}\s*/\s*\d{2,3}(?:\s*mm\s?hg)?|"
            r"\d+(?:\.\d+)?\s*(?:°\s?[fc]|/min|bpm|%|kg/m²|kg/m2))")
AFTER_TEST = _rx(r"\s*(?:[:\-–]|is|was)?\s*(?P<value>normal|negative|positive|wnl|"
                 r"within normal limits|unremarkable|elevated|raised)\b")

NEGATOR = _rx(r"(?:\bno\b|\bnot\b|\bwithout\b|\bnil\b|\bdenies\b|-ve for)")
CONDITIONAL = _rx(r"\b(?:if|in case of|watch for|monitor for)\b[^.;\n]*")
KNOWN_CASE = _rx(r"\bk/c/o\b(?:(?!\bno\b|\bnot\b|\bc/o\b|\bh/o\b)[^.;\n])*")
# A DURATION belongs to a drug only if the drug comes after the last of these.
BREAK = _rx(r"\br/v\b|\breview\b|\bf/u\b|\bfollow[- ]?up\b|\badv\b|\bc/o\b|\bdx\b|\breturn\b")
FILLER = {"", "no", "with", "and", "of", "seen", "noted", "present", "the", "a", "in", "both",
          "or", "also", "absent", "shows", "showed", "on"}


def build_vocab(train):
    """Test names and problems common enough in the training notes to look for everywhere."""
    def common(label, at_least):
        counts = {}
        for rec in train:
            for e in rec["entities"]:
                if e["label"] == label:
                    t = e["text"].lower()
                    counts[t] = counts.get(t, 0) + 1
        return sorted((t for t, n in counts.items() if n >= at_least and len(t) > 2
                       and t[0].isalpha() and t not in NOT_EVERYWHERE | UNSPECIFIC),
                      key=lambda t: (-len(t), t))

    return {"tests": common("TEST", MIN_TEST_COUNT),
            "problems": common("PROBLEM", MIN_PROBLEM_COUNT)}


class Note:
    """One record's entities, kept free of overlaps."""

    def __init__(self, rec):
        self.text = rec["text"]
        self.ents = [dict(e) for e in rec["entities"]]

    def free(self, start, end):
        return not any(start < e["end"] and e["start"] < end for e in self.ents)

    def add(self, start, end, label, **extra):
        while start < end and self.text[start] in " \t\n":
            start += 1
        while end > start and self.text[end - 1] in " \t\n,:;.":
            end -= 1
        if end <= start or not self.free(start, end):
            return None
        e = {"start": start, "end": end, "label": label, "text": self.text[start:end], **extra}
        if label == "PROBLEM" and "assertion" not in e:
            e["assertion"] = "absent" if self.negated(start) else "present"
        self.ents.append(e)
        return e

    def clause_before(self, start):
        return re.split(r"[.;:\n]|\bbut\b", self.text[:start])[-1]

    def negated(self, start):
        before = self.clause_before(start)
        found = list(NEGATOR.finditer(before))
        if not found:
            return False
        between = before[found[-1].end():]
        # "no murmur, RS crepitations": the next system of the examination is a new statement.
        if re.search(r"\b(?:RS|CVS|CNS|P/A)\b", between):
            return False
        return len(between.split()) <= 6 and not re.search(
            r"improv|relief|response|\bif\b|present", between, re.IGNORECASE)


def _relabel(e, label):
    e["label"] = label
    for key in ("assertion", "generic", "brand"):
        e.pop(key, None)
    if label == "PROBLEM":
        e["assertion"] = "present"


def _cut(note, e, at, first, second):
    """Turn one span into two: `first` up to `at`, `second` from there."""
    start, end = e["start"], e["end"]
    note.ents.remove(e)
    note.add(start, start + at, first)
    note.add(start + at, end, second)


def fix_labels(note):
    """Rules 6-10 on the spans the generator already marked."""
    for e in list(note.ents):
        text, low, label = e["text"], e["text"].lower(), e["label"]
        if label == "PROBLEM":
            if low in UNSPECIFIC or re.match(r"(?:persistent |worsening )?symptoms?\b", low):
                note.ents.remove(e)
            elif low.startswith("no "):
                e.update(start=e["start"] + 3, text=text[3:], assertion="absent")
            elif SURGERY.fullmatch(low):
                _relabel(e, "PROCEDURE")
            elif (low in ONGOING and e["assertion"] == "history"
                  and re.search(r"h/o [^.;\n]*$", note.text[:e["start"]], re.IGNORECASE)):
                e["assertion"] = "present"
        elif label == "PROCEDURE":
            if low in NOT_PROCEDURE:
                note.ents.remove(e)
            elif low in NOT_PROCEDURE_BUT_PROBLEM:
                _relabel(e, "PROBLEM")
            elif DIAGNOSTIC.search(low) and not SURGERY.search(low):
                _relabel(e, "TEST")
        elif label == "DRUG":
            if low in DRUG_CLASSES:
                note.ents.remove(e)
            elif low == "chemotherapy":
                _relabel(e, "PROCEDURE")
        elif label in ("ROUTE", "FREQUENCY", "STRENGTH", "DURATION"):
            fix_regimen(note, e)


def fix_regimen(note, e):
    """Rules 4 and 8: what is a route, a dose, a frequency or a duration."""
    low, label = e["text"].lower(), e["label"]
    split = re.match(r"(iv|im|sc|\d+ (?:tab|cap|puffs?))\s+(?=od|bd|tds|sos|q\d)|"
                     r"(sos)\s+(?=x\s*\d)", low)
    if split:
        head = split.group().strip()
        first = "ROUTE" if head in ("iv", "im", "sc") else "FREQUENCY" if head == "sos" else "DOSE"
        _cut(note, e, split.end(), first, "DURATION" if head == "sos" else "FREQUENCY")
    elif label == "ROUTE" and low in ("ors", "cough syrup", "clotrimazole cream"):
        e.update(label="DRUG", generic="oral rehydration salts" if low == "ors" else low,
                 brand=False)
    elif label == "ROUTE" and low == "otc":
        note.ents.remove(e)
    elif label != "FREQUENCY" and low in ("sos", "as needed", "stat", "prn"):
        e["label"] = "FREQUENCY"
    elif label == "DURATION" and low == "x sos":
        e.update(label="FREQUENCY", start=e["start"] + 2, text=e["text"][2:])
    elif label == "DURATION" and low in ("plenty", "start"):
        note.ents.remove(e)
    elif label == "FREQUENCY" and low in ("iv", "im", "sc", "inhaler"):
        e["label"] = "ROUTE"
    elif label in ("FREQUENCY", "STRENGTH") and re.fullmatch(
            r"\d+ (?:tab(?:let)?s?|caps?|puffs?|vial)", low):
        e["label"] = "DOSE"
    elif label == "STRENGTH" and re.search(r"/(?:kg|m²|m2)\b", low):
        e["label"] = "DOSE"


def split_results(note):
    """Rule 1 inside RESULT spans: take out test names, values and named findings."""
    for e in [x for x in note.ents if x["label"] == "RESULT"]:
        start, text = e["start"], e["text"]
        parts = []  # (start, end, label) relative to the span
        for m in PAIR.finditer(text):
            parts += [(*m.span("test"), "TEST"), (*m.span("value"), "RESULT")]
        for m in FINDING.finditer(text):
            if not any(m.start() < b and a < m.end() for a, b, _ in parts):
                parts.append((*m.span(), "PROBLEM"))
        if not parts:
            continue
        note.ents.remove(e)
        for a, b, label in sorted(parts):
            note.add(start + a, start + b, label)
        # A clause with nothing taken out of it stays RESULT ("clear lung fields"). Beside a
        # part, only a value stays ("6 mm"): the other words are its site or description.
        ends = [m.span() for m in re.finditer(r"[,;()&+—]|\band\b|\bwith\b", text)]
        for start_of, end_of in zip([0] + [b for _, b in ends], [a for a, _ in ends] + [len(text)]):
            inside = [(x, y) for x, y, _ in parts if x < end_of and start_of < y]
            cuts = [start_of] + [c for span in sorted(inside) for c in span] + [end_of]
            for x, y in zip(cuts[::2], cuts[1::2]):
                words = [m for m in re.finditer(r"\S+", text[x:y])]
                while words and words[0].group().lower().strip(":.-") in FILLER:
                    words.pop(0)
                while words and words[-1].group().lower().strip(":.-") in FILLER:
                    words.pop()
                if not words:
                    continue
                i, j = x + words[0].start(), x + words[-1].end()
                if re.search(r"\d" if inside else r"[A-Za-z]{3}|\d", text[i:j]):
                    note.add(start + i, start + j, "RESULT")


def mentions(term, text):
    return re.finditer(r"(?<![\w/-])" + re.escape(term) + r"(?![\w/-])", text, re.IGNORECASE)


def not_a_mention(label, text, m):
    """"avoid smoking", "dengue serology" and "BP control" do not name a problem or a test."""
    after = text[m.end():m.end() + 12]
    if label == "TEST":
        return bool(re.match(r"\s+control\b", after, re.IGNORECASE)
                    or re.search(r"\bdietary\s+$", text[:m.start()], re.IGNORECASE))
    before = re.split(r"[,.;:\n]", text[:m.start()])[-1]
    return label == "PROBLEM" and bool(
        re.search(r"\b(?:avoid|stop|quit|prevent)\b", before, re.IGNORECASE)
        or re.match(r"\s+(?:ns1|serology|igm|igg|antigen|ag\b|test|card|profile)", after,
                    re.IGNORECASE))


def add_missing(note, vocab):
    """Mentions the generator left unmarked."""
    text = note.text
    for regex in (VITAL, PAIR):
        for m in regex.finditer(text):
            tested = any(x["label"] == "TEST" and (x["start"], x["end"]) == m.span("test")
                         for x in note.ents)
            if tested or note.free(*m.span("test")):
                note.add(*m.span("test"), "TEST")
                note.add(*m.span("value"), "RESULT")
    for m in EXAM.finditer(text):
        before = note.clause_before(m.start())
        if re.search(r"prevent|avoid|risk of|non[- ]$", before, re.IGNORECASE):
            continue
        note.add(*m.span(), "PROBLEM")
    for m in FINDING.finditer(text):
        note.add(*m.span(), "PROBLEM")
    for m in RULED_OUT.finditer(text):
        if note.negated(m.start()):
            note.add(*m.span(), "PROBLEM", assertion="absent")
    for m in SURGERY.finditer(text):
        note.add(*m.span(), "PROCEDURE")
    for label, terms in (("TEST", vocab["tests"]), ("PROBLEM", vocab["problems"])):
        for term in terms:
            for m in mentions(term, text):
                if not not_a_mention(label, text, m):
                    note.add(*m.span(), label)
    for e in [x for x in note.ents if x["label"] == "TEST"]:
        m = AFTER_TEST.match(text, e["end"])
        if m:
            note.add(*m.span("value"), "RESULT")


def add_repeats(note):
    """Every mention of a marked problem, drug, test or procedure is marked."""
    terms = {}
    for e in sorted(note.ents, key=lambda e: e["start"]):
        if (e["label"] in ("PROBLEM", "DRUG", "TEST", "PROCEDURE") and len(e["text"]) > 1
                and e["text"][0].isalpha()):
            terms.setdefault(e["text"].lower(), e)
    for term in sorted(terms, key=len, reverse=True):
        first = terms[term]
        extra = {k: first[k] for k in ("generic", "brand") if k in first}
        for m in mentions(term, note.text):
            # Capitals keep short terms apart: "PR" the pulse rate, "pr" in other words.
            if len(term) <= 2 and m.group() != first["text"]:
                continue
            if not_a_mention(first["label"], note.text, m):
                continue
            if first["label"] == "PROBLEM" and not note.negated(m.start()):
                extra["assertion"] = first["assertion"] if first["assertion"] != "absent" \
                    else "present"
            elif first["label"] == "PROBLEM":
                extra["assertion"] = "absent"
            note.add(*m.span(), first["label"], **extra)


def fix_assertions(note):
    """Rules 5 and 6: conditional mentions, and "k/c/o X" is present."""
    conditions = [m.span() for m in CONDITIONAL.finditer(note.text)]
    known = [m.span() for m in KNOWN_CASE.finditer(note.text)
             if not re.search(r"(?:\bno|\bnot a)\s*$", note.text[:m.start()], re.IGNORECASE)]
    problems = [e for e in note.ents if e["label"] == "PROBLEM"]

    def inside(e, spans):
        return any(a <= e["start"] < b for a, b in spans)

    has = {e["text"].lower().split()[-1] for e in problems
           if e["assertion"] == "present" and not inside(e, conditions)}
    for e in problems:
        if inside(e, known):
            e["assertion"] = "present"
        elif inside(e, conditions) and e["assertion"] != "absent":
            after = note.text[e["end"]:e["end"] + 25]
            already = e["text"].lower().split()[-1] in has or re.match(
                r"\s*(?:persists?|worsens?|increases?|continues?|recurs?)", after, re.IGNORECASE)
            e["assertion"] = "present" if already else "possible"


def drop_non_drug_durations(note):
    """Rule 4: DURATION is for drugs only."""
    for e in [x for x in note.ents if x["label"] == "DURATION"]:
        line = note.text.rfind("\n", 0, e["start"]) + 1
        cut = max([line] + [m.end() for m in BREAK.finditer(note.text, 0, e["start"])])
        if not any(x["label"] == "DRUG" and cut <= x["start"] < e["start"] for x in note.ents):
            note.ents.remove(e)


def apply_rules(rec, vocab):
    """A copy of the record with the gold rules applied to its entities."""
    note = Note(rec)
    fix_labels(note)
    split_results(note)
    add_missing(note, vocab)
    add_repeats(note)
    fix_assertions(note)
    drop_non_drug_durations(note)
    return {**rec, "entities": sorted(note.ents, key=lambda e: e["start"]),
            "label_rules": "gold rules by script"}
