"""Write a new corpus version with the current checker: silver_v1 -> silver_v1.1.

    python scripts/recheck_corpus.py

Accepted notes that still pass are copied unchanged. Rejects that now pass are added, marked
"recovered": true. To give a recovered note the id, writing style and brand names it would have had
in the original run, the generator's random choices are replayed (same seed, size and batch), and
the replay is checked against every accepted note first. The input files are only read.
"""
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from clinicalm.notegen import (TagError, load_abbreviations, load_brands, parse_tagged,  # noqa: E402
                               swap_brands, to_record, validate)
from clinicalm.rxcheck import check, load_rules  # noqa: E402
from generate_notes import STYLES, pick_seeds  # noqa: E402

SAME = ("text", "entities", "abbreviations")


def read(path):
    with open(path, encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f if line.strip()]


def replay(accepted, rejects, seed, n, batch, scenario_frac):
    """Yield (accepted line or None, reject row or None, rebuilt record) in generation order."""
    rng = random.Random(seed)
    brands, abbrs = load_brands(), load_abbreviations()
    seeds = pick_seeds(n, scenario_frac, rng)
    by_id = {json.loads(line)["id"]: line for line in accepted}
    left = iter(rejects)
    for b in range(0, len(seeds), batch):
        group = seeds[b:b + batch]
        styles = []
        for kind, _, _ in group:
            styles.append(rng.choice(STYLES[:3] if kind == "scenario" else STYLES))
            rng.choice([8, 12, 18])  # note length, drawn right after the style
        for j, ((kind, key, _), style) in enumerate(zip(group, styles)):
            rid, src = ((f"scn-{seed}-{b + j:05d}", f"scenario:{key}") if kind == "scenario"
                        else (f"acn-{key}-v1", f"augmented_clinical_notes:{key}"))
            line = by_id.pop(rid, None)
            row = None if line else next(left, None)
            old = json.loads(line) if line else row
            if old is None or old["source"] != src:
                sys.exit(f"replay does not match the corpus at {rid}: check --seed, --n and --batch")
            try:
                rec = to_record(swap_brands(parse_tagged(old["tagged"]), brands, rng), abbrs)
                if validate(rec):
                    raise TagError("invalid offsets")
            except TagError:
                rec = None
            if line and (rec is None or old["style"] != style or any(rec[k] != old[k] for k in SAME)):
                sys.exit(f"replay rebuilds {rid} differently: lexicon or parser has changed")
            yield line, row, rec and {"id": rid, "source": src, "style": style, **rec}
    if by_id or next(left, None):
        sys.exit("some notes were not reached by the replay: check --n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?", default=str(ROOT / "data/generated/silver_v1.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "data/generated/silver_v1.1.jsonl"))
    ap.add_argument("--seed", type=int, default=2026, help="as used to generate the corpus")
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--scenario-frac", type=float, default=0.9)
    ap.add_argument("--force", action="store_true", help="overwrite an existing output")
    args = ap.parse_args()

    src, out = Path(args.src), Path(args.out)
    if out.resolve() == src.resolve():
        sys.exit("--out must not be the input file")
    if out.exists() and not args.force:
        sys.exit(f"{out} exists. Use --force to overwrite it.")
    accepted, rejects = read(src), [json.loads(x) for x in read(src.with_suffix(".rejects.jsonl"))]
    rules = load_rules()

    good, bad, kept, recovered, dropped = [], [], 0, 0, 0
    for line, row, rec in replay(accepted, rejects, args.seed, args.n, args.batch, args.scenario_frac):
        if rec is None:
            bad.append(row)
            continue
        errors, unchecked = check(rec, rules)
        tagged = json.loads(line)["tagged"] if line else row["tagged"]
        if errors:
            dropped += bool(line)
            bad.append({"source": rec["source"], "error": "rx: " + "; ".join(errors), "tagged": tagged})
        elif line:
            kept += 1
            good.append(line)
        else:
            recovered += 1
            good.append(json.dumps({**rec, "rx_unchecked": unchecked, "tagged": tagged,
                                    "recovered": True}, ensure_ascii=False))

    for path, lines in ((out, good), (out.with_suffix(".rejects.jsonl"),
                                      [json.dumps(r, ensure_ascii=False) for r in bad])):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(line + "\n" for line in lines)
    print(f"{out.name}: {len(good)} accepted ({kept} kept, {recovered} recovered, "
          f"{dropped} newly rejected), {len(bad)} rejected")


if __name__ == "__main__":
    main()
