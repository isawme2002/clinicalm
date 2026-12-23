"""Write the gold-pool / dev / train split of a silver corpus.

    python scripts/split.py                      # silver_v1 -> data/generated/split_v1/
    python scripts/split.py data/generated/silver_v1.1.jsonl \\
        --keep data/generated/split_v1/manifest.csv --out data/generated/split_v1.1

The input file is only read. The gold pool is for hand correction and must not be used for
training. Its labels are still silver until someone corrects them.
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from clinicalm.split import DEV, EXCLUDED, GOLD, TRAIN, split, stratum  # noqa: E402

FILES = {GOLD: "gold_pool.jsonl", DEV: "dev.jsonl", TRAIN: "train.jsonl"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data", nargs="?", default=str(ROOT / "data/generated/silver_v1.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "data/generated/split_v1"))
    ap.add_argument("--gold", type=int, default=250)
    ap.add_argument("--dev", type=int, default=200)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--threshold", type=float, default=0.5, help="near-duplicate similarity")
    ap.add_argument("--keep", help="manifest.csv of an earlier split whose sides must not change")
    ap.add_argument("--force", action="store_true", help="overwrite an existing split")
    args = ap.parse_args()

    out = Path(args.out)
    manifest = out / "manifest.csv"
    if manifest.exists() and not args.force:
        sys.exit(f"{manifest} exists. Use --force to overwrite it, or --out for a new folder.")
    with open(args.data, encoding="utf-8") as f:
        recs = [json.loads(line) for line in f if line.strip()]
    keep = None
    if args.keep:
        with open(args.keep, encoding="utf-8", newline="") as f:
            keep = {r["id"]: r["split"] for r in csv.DictReader(f)}
    sides = split(recs, args.gold, args.dev, args.seed, args.threshold, keep)

    out.mkdir(parents=True, exist_ok=True)
    recs.sort(key=lambda r: r["id"])
    for side, name in FILES.items():
        with open(out / name, "w", encoding="utf-8", newline="\n") as f:
            for r in recs:
                if sides[r["id"]] == side:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(manifest, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "split", "condition"])
        w.writerows([r["id"], sides[r["id"]], stratum(r)] for r in recs)
    n = Counter(sides.values())
    print(f"{out}: " + ", ".join(f"{side} {n[side]}" for side in (GOLD, DEV, TRAIN, EXCLUDED)))


if __name__ == "__main__":
    main()
