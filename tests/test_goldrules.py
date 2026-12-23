from clinicalm.goldrules import apply_rules, build_vocab

VOCAB = {"tests": ["cbc"], "problems": ["fever"]}


def run(text, *entities):
    """Apply the rules to a note whose silver labels are given as (text, label[, assertion])."""
    ents, at = [], 0
    for span, label, *assertion in entities:
        start = text.index(span, at)
        at = start + len(span)
        e = {"start": start, "end": at, "label": label, "text": span}
        if assertion:
            e["assertion"] = assertion[0]
        ents.append(e)
    out = apply_rules({"id": "x", "text": text, "entities": ents}, VOCAB)["entities"]
    assert all(text[e["start"]:e["end"]] == e["text"] for e in out)
    assert all(a["end"] <= b["start"] for a, b in zip(out, out[1:]))
    return [(e["text"], e["label"], e["assertion"]) if e["label"] == "PROBLEM"
            else (e["text"], e["label"]) for e in out]


def test_named_findings_in_results_are_problems():
    got = run("ECG: LVH. CXR: clear lung fields, no infiltrates", ("ECG", "TEST"), ("LVH", "RESULT"),
              ("CXR", "TEST"), ("clear lung fields, no infiltrates", "RESULT"))
    assert got == [("ECG", "TEST"), ("LVH", "PROBLEM", "present"), ("CXR", "TEST"),
                   ("clear lung fields", "RESULT"), ("infiltrates", "PROBLEM", "absent")]


def test_a_value_beside_a_finding_stays_a_result():
    got = run("USG: right renal calculus 6 mm", ("right renal calculus 6 mm", "RESULT"))
    assert got == [("right renal calculus", "PROBLEM", "present"), ("6 mm", "RESULT")]


def test_lists_of_values_and_vital_signs():
    got = run("BP 130/85 mmHg. CBC: WBC 12,500/cmm, platelets 1.8 lac",
              ("WBC 12,500/cmm, platelets 1.8 lac", "RESULT"))
    assert got == [("BP", "TEST"), ("130/85 mmHg", "RESULT"), ("CBC", "TEST"), ("WBC", "TEST"),
                   ("12,500/cmm", "RESULT"), ("platelets", "TEST"), ("1.8 lac", "RESULT")]


def test_conditional_mentions():
    got = run("c/o fever x 3d. r/v if fever persists or rash appears",
              ("fever", "PROBLEM", "present"), ("fever", "PROBLEM", "possible"),
              ("rash", "PROBLEM", "present"))
    assert [a for *_, a in got] == ["present", "present", "possible"]


def test_known_case_is_present_and_negation_is_marked():
    got = run("k/c/o DM, HTN. no h/o fever or cough", ("DM", "PROBLEM", "absent"),
              ("HTN", "PROBLEM", "present"))
    assert got == [("DM", "PROBLEM", "present"), ("HTN", "PROBLEM", "present"),
                   ("fever", "PROBLEM", "absent"), ("cough", "PROBLEM", "absent")]


def test_shorthand_is_left_alone_but_negated_signs_are_marked():
    got = run("o/e GC fair, P/A soft, non-tender, NT, afebrile, no pedal oedema")
    assert got == [("pedal oedema", "PROBLEM", "absent")]


def test_surgery_is_a_procedure():
    got = run("h/o appendectomy. h/o cholecystectomy 2019",
              ("appendectomy", "PROBLEM", "history"))
    assert got == [("appendectomy", "PROCEDURE"), ("cholecystectomy", "PROCEDURE")]


def test_duration_is_for_drugs_only():
    got = run("Rx: Crocin x 5d. r/v if no relief x 3d", ("Crocin", "DRUG"), ("x 5d", "DURATION"),
              ("x 3d", "DURATION"))
    assert got == [("Crocin", "DRUG"), ("x 5d", "DURATION")]


def test_doses_routes_and_drug_classes():
    got = run("Rx: Monocef IV OD, 1 tab SOS. Adv: ORS, avoid NSAIDs", ("Monocef", "DRUG"),
              ("IV OD", "FREQUENCY"), ("1 tab SOS", "FREQUENCY"), ("ORS", "ROUTE"),
              ("NSAIDs", "DRUG"))
    assert got == [("Monocef", "DRUG"), ("IV", "ROUTE"), ("OD", "FREQUENCY"), ("1 tab", "DOSE"),
                   ("SOS", "FREQUENCY"), ("ORS", "DRUG")]


def test_every_mention_is_marked_but_not_advice_to_avoid():
    got = run("c/o smoking cough. Adv: avoid cough triggers. Dx: cough", ("cough", "PROBLEM", "present"))
    assert len([x for x in got if x[0] == "cough"]) == 2


def test_vocabulary_comes_from_common_training_labels():
    recs = [{"entities": [{"label": "TEST", "text": "CBC"}]}] * 5
    assert build_vocab(recs) == {"tests": ["cbc"], "problems": []}


def test_negation_stops_at_the_next_system():
    got = run("CVS no murmur, RS coarse crepitations")
    assert got == [("murmur", "PROBLEM", "absent"), ("coarse crepitations", "PROBLEM", "present")]
