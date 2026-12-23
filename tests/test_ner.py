from clinicalm.ner import IGNORE, TAGS, decode, encode, score, untagged_repeats

TEXT = "c/o fever, no cough. fever since 2 days"
REC = {"text": TEXT, "entities": [
    {"start": 4, "end": 9, "label": "PROBLEM", "text": "fever", "assertion": "present"},
    {"start": 14, "end": 19, "label": "PROBLEM", "text": "cough", "assertion": "absent"},
]}
# "[CLS]", then "c/o", "fe", "##ver", "no", "cough", the second "fever", "[SEP]"
OFFSETS = [(0, 0), (0, 3), (4, 6), (6, 9), (11, 13), (14, 19), (21, 26), (0, 0)]


def names(ids):
    return [TAGS[i] if i != IGNORE else None for i in ids]


def test_untagged_repeats_are_whole_words_outside_tags():
    assert untagged_repeats(REC) == [(21, 26)]
    rec = {"text": "OD Tab. X OD, period", "entities": [{"start": 0, "end": 2, "text": "OD"}]}
    assert untagged_repeats(rec) == [(10, 12)]  # not the "od" inside "period"


def test_encode_tags_subtokens_and_masks_repeats():
    tags, assertions = encode(OFFSETS, REC)
    assert names(tags) == [None, "O", "B-PROBLEM", "I-PROBLEM", "O", "B-PROBLEM", None, None]
    assert assertions == [IGNORE, IGNORE, 0, 0, IGNORE, 1, IGNORE, IGNORE]
    assert names(encode(OFFSETS, REC, mask_repeats=False)[0])[6] == "O"


def test_window_starting_inside_an_entity_gets_an_inside_tag():
    assert names(encode([(6, 9)], REC)[0]) == ["I-PROBLEM"]


def test_decode_undoes_encode():
    tags, assertions = encode(OFFSETS, REC, mask_repeats=False)
    tags = [max(t, 0) for t in tags]
    assertions = [max(a, 0) for a in assertions]
    spans = decode(OFFSETS, tags, assertions)
    assert spans == [{"start": 4, "end": 9, "label": "PROBLEM", "assertion": "present"},
                     {"start": 14, "end": 19, "label": "PROBLEM", "assertion": "absent"}]


def test_inside_tag_of_another_type_starts_a_new_span():
    ids = [TAGS.index("B-DRUG"), TAGS.index("I-DOSE"), TAGS.index("I-DOSE")]
    spans = decode([(0, 3), (4, 5), (6, 9)], ids, [0, 0, 0])
    assert spans == [{"start": 0, "end": 3, "label": "DRUG"},
                     {"start": 4, "end": 9, "label": "DOSE"}]


def test_score_needs_exact_spans_and_reports_assertions_separately():
    pred = [{"start": 4, "end": 9, "label": "PROBLEM", "assertion": "absent"},
            {"start": 14, "end": 18, "label": "PROBLEM", "assertion": "absent"}]
    m = score([REC], [pred])
    assert m["micro"]["precision"] == 0.5 and m["micro"]["recall"] == 0.5
    assert m["assertion_accuracy"] == 0.0 and m["problem_with_assertion"]["f1"] == 0.0
    perfect = score([REC], [REC["entities"]])
    assert perfect["micro"]["f1"] == perfect["macro_f1"] == perfect["assertion_accuracy"] == 1.0
