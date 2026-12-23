"""Check a labelled .jsonl file and print label statistics.

    .venv/bin/python scripts/validate.py data/generated/pilot.jsonl
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from clinicalm.notegen import validate  # noqa: E402

labels, assertions, abbrs, bad, n = Counter(), Counter(), Counter(), 0, 0
brand = generic = 0
for line in open(sys.argv[1], encoding="utf-8"):
    rec = json.loads(line)
    n += 1
    errs = validate(rec)
    if errs:
        bad += 1
        print(rec["id"], errs)
    for e in rec["entities"]:
        labels[e["label"]] += 1
        if e["label"] == "PROBLEM":
            assertions[e["assertion"]] += 1
        if e["label"] == "DRUG":
            brand += e["brand"]
            generic += not e["brand"]
    abbrs.update(a["abbr"] for a in rec["abbreviations"])

print(f"{n} records, {bad} invalid")
print("entities:", dict(labels.most_common()))
print("assertions:", dict(assertions.most_common()))
print(f"drugs: {brand} brand, {generic} generic")
print(f"abbreviations: {sum(abbrs.values())} uses of {len(abbrs)} distinct;",
      "top:", ", ".join(a for a, _ in abbrs.most_common(15)))
