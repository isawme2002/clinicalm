"""Write a copy of a split's train and dev files with the gold-label rules applied.

    python scripts/split.py data/generated/silver_v1.1.jsonl \\
        --keep data/generated/split_v1/manifest.csv --out data/generated/split_v1.1
    python scripts/apply_gold_rules.py          # split_v1.1 -> data/generated/split_v1.1_rules/

The input files are only read, and the gold pool is never opened. `changes.jsonl` lists every span
that was added, removed or changed, so a sample can be checked by reading it.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from clinicalm.goldrules import apply_rules, build_vocab  # noqa: E402
from clinicalm.notegen import validate  # noqa: E402

DATA = ROOT / "data/generated"


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def keys(rec):
    return {(e["start"], e["end"], e["label"], e.get("assertion") or "") for e in rec["entities"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default=str(DATA / "split_v1.1"))
    ap.add_argument("--out", default=str(DATA / "split_v1.1_rules"))
    ap.add_argument("--force", action="store_true", help="overwrite existing output")
    args = ap.parse_args()

    split, out = Path(args.split), Path(args.out)
    if (out / "train.jsonl").exists() and not args.force:
        sys.exit(f"{out} exists. Use --force to overwrite it, or --out for a new folder.")
    files = {name: load(split / f"{name}.jsonl") for name in ("train", "dev")}
    vocab = build_vocab(files["train"])
    out.mkdir(parents=True, exist_ok=True)
    changes = []
    for name, recs in files.items():
        new = [apply_rules(r, vocab) for r in recs]
        added, removed, changed_notes = Counter(), Counter(), 0
        for old, rec in zip(recs, new):
            errors = validate(rec)
            if errors:
                sys.exit(f"{rec['id']}: {errors}")
            gone, came = keys(old) - keys(rec), keys(rec) - keys(old)
            changed_notes += bool(gone or came)
            for action, spans, count in (("removed", gone, removed), ("added", came, added)):
                for start, end, label, assertion in sorted(spans):
                    count[label] += 1
                    changes.append({"file": name, "id": rec["id"], "action": action,
                                    "start": start, "end": end, "label": label,
                                    "assertion": assertion, "text": rec["text"][start:end]})
        with open(out / f"{name}.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for rec in new:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        before = sum(len(r["entities"]) for r in recs)
        after = sum(len(r["entities"]) for r in new)
        print(f"{name}: {len(new)} notes, {changed_notes} changed, entities {before} -> {after}")
        print("  added  ", dict(added.most_common()))
        print("  removed", dict(removed.most_common()))
    with open(out / "changes.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for c in changes:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
