"""Re-score a pilot's raw LLM outputs with the current parser and prescription checker.

    .venv/bin/python scripts/rescore.py data/generated/pilot_v4_8b.jsonl data/generated/pilot_v4_32b.jsonl

Reads both the accepted file and its .rejects.jsonl, so checker changes can be compared fairly
across models without regenerating.
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from clinicalm.notegen import (TagError, load_abbreviations, load_brands, parse_tagged,  # noqa: E402
                               swap_brands, to_record, validate)
from clinicalm.rxcheck import check, load_rules  # noqa: E402

brands, abbrs, rules = load_brands(), load_abbreviations(), load_rules()
for path in map(Path, sys.argv[1:]):
    rows = [json.loads(l) for p in (path, path.with_suffix(".rejects.jsonl")) for l in open(p, encoding="utf-8")]
    status, reasons = Counter(), Counter()
    for r in rows:
        try:
            rec = to_record(swap_brands(parse_tagged(r["tagged"]), brands, random.Random(0)), abbrs)
            if validate(rec):
                raise TagError("invalid offsets")
        except TagError:
            status["bad tags"] += 1
            continue
        errors, _ = check(rec, rules)
        if errors:
            status["bad prescription"] += 1
            reasons.update(e.split(": ", 1)[-1].split(" ")[0] if ": " in e else e for e in errors)
        else:
            status["accepted"] += 1
    n = len(rows)
    print(f"{path.name}: {n} notes | " + " | ".join(f"{k} {v} ({v / n:.0%})"
                                                    for k, v in status.most_common()))
