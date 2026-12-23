"""Split a silver corpus into gold-pool, dev and train sets.

Near-duplicate notes (word 3-gram Jaccard, with drug names mapped to generics and numbers masked)
always stay on the same side. The gold pool and dev set are drawn in proportion to the seed
conditions. When a previous split is passed as `keep`, its notes keep their side, so re-checked
notes can be added later without changing the gold or dev sets.
"""
import random
import re
from collections import Counter, defaultdict

GOLD, DEV, TRAIN, EXCLUDED = "gold", "dev", "train", "excluded"


def shingles(rec, k=3):
    """Word k-grams of the note, ignoring brand names and numbers."""
    text = rec["text"]
    for e in sorted(rec.get("entities", []), key=lambda e: -e["start"]):
        if e["label"] == "DRUG" and e.get("generic"):
            text = text[:e["start"]] + e["generic"] + text[e["end"]:]
    words = re.findall(r"[a-z#]+", re.sub(r"\d+", "#", text.lower()))
    return {tuple(words[i:i + k]) for i in range(max(1, len(words) - k + 1))}


def clusters(recs, threshold):
    """Groups of record indices linked by a similarity of `threshold` or more."""
    sets = [shingles(r) for r in recs]
    parent = list(range(len(recs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(sets):
        for j in range(i + 1, len(sets)):
            inter = len(a & sets[j])
            if inter and inter / (len(a) + len(sets[j]) - inter) >= threshold:
                parent[find(j)] = find(i)
    groups = defaultdict(list)
    for i in range(len(recs)):
        groups[find(i)].append(i)
    return list(groups.values())


def stratum(rec):
    """The seed condition of a scenario note; all case-report notes form one group."""
    kind, _, key = rec["source"].partition(":")
    return key if kind == "scenario" else "case report"


def quotas(sizes, n):
    """Share n over the strata in proportion to their size (largest remainder)."""
    total = sum(sizes.values())
    exact = {s: n * c / total for s, c in sizes.items()}
    out = {s: int(x) for s, x in exact.items()}
    for s in sorted(exact, key=lambda s: (out[s] - exact[s], s))[:n - sum(out.values())]:
        out[s] += 1
    return out


def split(recs, n_gold=250, n_dev=200, seed=2026, threshold=0.5, keep=None):
    """Return {record id: side}. `keep` is an earlier result of this function."""
    recs = sorted(recs, key=lambda r: r["id"])  # the result must not depend on file order
    if len({r["id"] for r in recs}) != len(recs):
        raise ValueError("record ids are not unique")
    if n_gold + n_dev >= len(recs):
        raise ValueError(f"gold ({n_gold}) + dev ({n_dev}) leaves no training notes")
    groups = clusters(recs, threshold)
    out = {}

    if keep:
        missing = [i for i, side in keep.items() if side in (GOLD, DEV) and
                   i not in {r["id"] for r in recs}]
        if missing:
            raise ValueError(f"{len(missing)} gold/dev notes are missing from the input, "
                             f"e.g. {missing[0]}")
        for g in groups:
            held = any(keep.get(recs[i]["id"]) in (GOLD, DEV) for i in g)
            for i in g:
                rid = recs[i]["id"]
                # A new note that resembles a gold or dev note is left out altogether.
                out[rid] = keep.get(rid) or (EXCLUDED if held else TRAIN)
        return out

    rng = random.Random(seed)
    rng.shuffle(groups)
    # A group counts towards the condition most of its notes come from.
    group_stratum = [Counter(stratum(recs[i]) for i in g).most_common(1)[0][0] for g in groups]
    sizes = Counter()
    for g, s in zip(groups, group_stratum):
        sizes[s] += len(g)
    want = {GOLD: quotas(sizes, n_gold), DEV: quotas(sizes, n_dev)}
    left = {GOLD: n_gold, DEV: n_dev}
    side = [TRAIN] * len(groups)
    # First pass keeps the condition shares; the second fills anything a large group left short.
    for by_condition in (True, False):
        for k, (g, s) in enumerate(zip(groups, group_stratum)):
            if side[k] != TRAIN:
                continue
            for name in (GOLD, DEV):
                if len(g) <= left[name] and (not by_condition or len(g) <= want[name][s]):
                    side[k] = name
                    left[name] -= len(g)
                    want[name][s] -= len(g)
                    break
    for k, g in enumerate(groups):
        for i in g:
            out[recs[i]["id"]] = side[k]
    return out
