"""Train the BERT baseline on each combination of training labels and training notes.

    python scripts/apply_gold_rules.py      # first; see its docstring
    python scripts/retrain_ablation.py      # 4 arms x 3 seeds -> models/bert_rules/<arm>_s<seed>/

Arms: `silver` (the baseline's 1,264 notes), `notes` (1,339 silver notes), `rules` (the 1,264
with the gold rules applied) and `both` (1,339 with the rules). Every other setting is the
baseline's. The setup is picked by dev F1, never by gold (see score_gold_ablation.py). Runs that
already have a metrics.json are skipped, so the script can be restarted.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data/generated"
OUT = ROOT / "models/bert_rules"
SEEDS = (2026, 2027, 2028)
# arm: (training file, dev file with the same kind of labels)
ARMS = {
    "silver": (DATA / "split_v1/train.jsonl", DATA / "split_v1/dev.jsonl"),
    "notes": (DATA / "split_v1.1/train.jsonl", DATA / "split_v1.1/dev.jsonl"),
    "rules": (DATA / "split_v1.1_rules/train_v1_notes.jsonl", DATA / "split_v1.1_rules/dev.jsonl"),
    "both": (DATA / "split_v1.1_rules/train.jsonl", DATA / "split_v1.1_rules/dev.jsonl"),
}


def run_dir(arm, seed):
    """The first baseline run (silver, seed 2026) already exists and is used as it is."""
    if (arm, seed) == ("silver", 2026):
        return ROOT / "models/bert_ner_v1"
    return OUT / f"{arm}_s{seed}"


def finished(out):
    """A run is complete when its metrics.json, written after the model, can be read."""
    try:
        json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (out / "model.pt").exists()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for seed in SEEDS:  # all arms of one seed first, so a stopped run still compares them
        for arm, (train, dev) in ARMS.items():
            out = run_dir(arm, seed)
            if finished(out):
                print(f"{arm} seed {seed}: done already", flush=True)
                continue
            out.mkdir(parents=True, exist_ok=True)
            print(f"{arm} seed {seed}: training", flush=True)
            with open(out / "train.log", "w", encoding="utf-8") as log:
                subprocess.run([sys.executable, str(ROOT / "scripts/train_ner.py"), "--train",
                                str(train), "--dev", str(dev), "--seed", str(seed), "--out",
                                str(out)], stdout=log, stderr=subprocess.STDOUT, check=True)
            run = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
            print(f"{arm} seed {seed}: dev F1 {run['dev']['micro']['f1']:.3f}, "
                  f"{run['seconds']} s", flush=True)


if __name__ == "__main__":
    main()
