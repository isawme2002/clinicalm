"""Token labels and scoring for the NER + assertion baseline. No torch here, so it is quick to test.

Each subtoken gets a BIO tag over the 10 entity types, and each PROBLEM subtoken also gets an
assertion. Scoring is on character spans against the record, so any model can be compared.
"""
import re
from collections import Counter

from clinicalm.notegen import LABELS

ENTITY_LABELS = sorted(LABELS)
TAGS = ["O"] + [f"{p}-{label}" for label in ENTITY_LABELS for p in "BI"]
ASSERTION_LIST = ["present", "absent", "possible", "history", "family"]
IGNORE = -100  # skipped by torch's cross-entropy


def untagged_repeats(rec):
    """Spans that repeat a tagged term of the same note but carry no tag (a silver-label gap)."""
    low = rec["text"].lower()
    taken = [(e["start"], e["end"]) for e in rec["entities"]]
    found = set()
    for term in {e["text"].lower() for e in rec["entities"]}:
        for m in re.finditer(r"(?<!\w)" + re.escape(term) + r"(?!\w)", low):
            if not any(m.start() < b and a < m.end() for a, b in taken):
                found.add((m.start(), m.end()))
    return sorted(found)


def encode(offsets, rec, mask_repeats=True):
    """(tag ids, assertion ids) for subtokens given as (start, end) character offsets.

    Special and padding tokens have empty offsets and are ignored. With `mask_repeats`, untagged
    repeats are ignored too, so the model is not taught that they are outside any entity.
    """
    repeats = untagged_repeats(rec) if mask_repeats else []
    tags, assertions = [], []
    for s, e in offsets:
        tag, assertion = IGNORE, IGNORE
        if e > s:
            ent = next((x for x in rec["entities"] if s < x["end"] and x["start"] < e), None)
            if ent:
                first = s <= ent["start"]
                tag = TAGS.index(("B-" if first else "I-") + ent["label"])
                if ent["label"] == "PROBLEM":
                    assertion = ASSERTION_LIST.index(ent["assertion"])
            elif not any(s < b and a < e for a, b in repeats):
                tag = TAGS.index("O")
        tags.append(tag)
        assertions.append(assertion)
    return tags, assertions


def decode(offsets, tag_ids, assertion_ids):
    """Character spans from per-subtoken predictions, in text order.

    An I- tag that does not continue a span of its own type starts a new one. A PROBLEM takes the
    assertion that most of its subtokens predicted.
    """
    spans, open_span = [], None
    for (s, e), t, a in zip(offsets, tag_ids, assertion_ids):
        if e <= s:
            continue
        tag = TAGS[t]
        if tag == "O":
            open_span = None
            continue
        prefix, label = tag.split("-", 1)
        if prefix == "B" or not open_span or open_span["label"] != label:
            open_span = {"start": s, "end": e, "label": label, "votes": []}
            spans.append(open_span)
        open_span["end"] = e
        open_span["votes"].append(a)
    for span in spans:
        votes = span.pop("votes")
        if span["label"] == "PROBLEM":
            span["assertion"] = ASSERTION_LIST[Counter(votes).most_common(1)[0][0]]
    return spans


def prf(correct, predicted, gold):
    p = correct / predicted if predicted else 0.0
    r = correct / gold if gold else 0.0
    return {"precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0,
            "gold": gold, "predicted": predicted, "correct": correct}


def score(recs, predictions):
    """Exact-span scores per label and per PROBLEM assertion. `predictions` follows `recs`.

    `assertion_accuracy` counts only PROBLEMs whose span was found. `problem_with_assertion`
    needs both the span and the assertion to be right.
    """
    gold, pred, hit = Counter(), Counter(), Counter()
    a_gold, a_pred, a_hit = Counter(), Counter(), Counter()
    found = right = 0
    for rec, spans in zip(recs, predictions, strict=True):
        want = {(e["start"], e["end"], e["label"]): e.get("assertion") for e in rec["entities"]}
        got = {(e["start"], e["end"], e["label"]): e.get("assertion") for e in spans}
        for key, assertion in want.items():
            gold[key[2]] += 1
            if key[2] == "PROBLEM":
                a_gold[assertion] += 1
        for key, assertion in got.items():
            pred[key[2]] += 1
            if key[2] == "PROBLEM":
                a_pred[assertion] += 1
            if key in want:
                hit[key[2]] += 1
                if key[2] == "PROBLEM":
                    found += 1
                    if want[key] == assertion:
                        right += 1
                        a_hit[assertion] += 1
    labels = {x: prf(hit[x], pred[x], gold[x]) for x in ENTITY_LABELS if gold[x] or pred[x]}
    in_gold = [v["f1"] for v in labels.values() if v["gold"]]
    return {
        "micro": prf(sum(hit.values()), sum(pred.values()), sum(gold.values())),
        "macro_f1": sum(in_gold) / len(in_gold) if in_gold else 0.0,
        "labels": labels,
        "assertion_accuracy": right / found if found else 0.0,
        "problem_with_assertion": prf(right, pred["PROBLEM"], gold["PROBLEM"]),
        "assertions": {x: prf(a_hit[x], a_pred[x], a_gold[x])
                       for x in ASSERTION_LIST if a_gold[x] or a_pred[x]},
    }
