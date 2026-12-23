from collections import Counter

import pytest

from clinicalm.split import DEV, EXCLUDED, GOLD, TRAIN, quotas, shingles, split

WORDS = "abcdefghij"


def note(i, condition="dengue fever", text=None):
    # Each note gets its own vocabulary, so no two are alike unless `text` says so.
    tag = "".join(WORDS[int(d)] for d in f"{i:04d}")
    return {"id": f"n{i:04d}", "source": f"scenario:{condition}",
            "text": text or " ".join(f"{tag}{w}" for w in WORDS), "entities": []}


def corpus():
    recs = [note(i, "hypertension" if i < 60 else "dengue fever") for i in range(100)]
    same = "c/o fever and headache for days no vomiting adequate oral fluids advised"
    recs += [note(i, text=same) for i in range(100, 110)]
    return recs


def test_sizes_and_near_duplicates_stay_together():
    sides = split(corpus(), n_gold=20, n_dev=10)
    n = Counter(sides.values())
    assert n[GOLD] == 20 and n[DEV] == 10 and n[TRAIN] == 80
    assert len({sides[f"n{i:04d}"] for i in range(100, 110)}) == 1


def test_same_result_whatever_the_file_order():
    assert split(corpus(), 20, 10) == split(corpus()[::-1], 20, 10)


def test_conditions_are_shared_in_proportion():
    recs = [note(i, "hypertension" if i < 60 else "dengue fever") for i in range(100)]
    sides = split(recs, n_gold=20, n_dev=10)
    gold = Counter(r["source"] for r in recs if sides[r["id"]] == GOLD)
    assert gold == {"scenario:hypertension": 12, "scenario:dengue fever": 8}
    assert quotas({"a": 1, "b": 1, "c": 1}, 2) == {"a": 1, "b": 1, "c": 0}


def test_brands_and_numbers_do_not_hide_a_duplicate():
    a = {"text": "Tab. Dolo 650 TDS for 3 days",
         "entities": [{"start": 5, "end": 13, "label": "DRUG", "generic": "paracetamol"}]}
    b = {"text": "Tab. Crocin TDS for 5 days",
         "entities": [{"start": 5, "end": 11, "label": "DRUG", "generic": "paracetamol"}]}
    assert shingles(a) == shingles(b)


def test_adding_notes_later_leaves_gold_and_dev_alone():
    recs = corpus()
    first = split(recs, 20, 10)
    held = next(r for r in recs[:100] if first[r["id"]] == GOLD)
    extra = [note(500, text=held["text"]), note(501)]
    second = split(recs + extra, 20, 10, keep=first)
    assert {i: s for i, s in second.items() if i in first} == first
    assert second["n0500"] == EXCLUDED and second["n0501"] == TRAIN


def test_a_missing_gold_note_is_an_error():
    recs = corpus()
    first = split(recs, 20, 10)
    held = next(i for i, s in first.items() if s == GOLD)
    with pytest.raises(ValueError, match="missing"):
        split([r for r in recs if r["id"] != held], 20, 10, keep=first)
