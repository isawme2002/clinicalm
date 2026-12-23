"""Score every run of the label ablation on the AI-reviewed gold set.

    python scripts/score_gold_ablation.py       # after scripts/retrain_ablation.py
    python scripts/score_gold_ablation.py --seeds 2026 --cpu     # one finished set, GPU left alone

The gold set was reviewed by an AI (Claude), not by a doctor or other person. The setup is picked by
mean dev F1 on one dev file for all four arms (split_v1.1_rules/dev.jsonl, labelled under the frozen
rules), never by gold. Ayyas set this on 2026-12-23, after the seed 2026 gold scores had been seen.
Figures are mean +- sample standard deviation (n-1) over the seeds. The results go to
models/bert_rules/gold_scores.json.
"""
import argparse
import json
import sys
from statistics import mean, stdev

import torch
from retrain_ablation import ARMS, DATA, OUT, SEEDS, run_dir
from transformers import AutoTokenizer

from train_ner import Tagger, features, load, predict  # also puts the repo on sys.path

sys.stdout.reconfigure(encoding="utf-8")
from clinicalm.ner import score  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--cpu", action="store_true", help="do not touch the GPU")
    opts = ap.parse_args()
    if opts.cpu:
        torch.set_num_threads(4)  # leave cores for a training run on the GPU

    gold = load(DATA / "gold_ai_v1/gold_ai_reviewed.jsonl")
    held = {r["id"] for r in gold}
    devs = {"dev_silver": load(DATA / "split_v1/dev.jsonl"),
            "dev_rules": load(DATA / "split_v1.1_rules/dev.jsonl")}
    for train, _ in ARMS.values():
        assert not held & {r["id"] for r in load(train)}, f"gold notes in {train}"

    device = torch.device("cuda" if torch.cuda.is_available() and not opts.cpu else "cpu")
    results = {}
    for arm in ARMS:
        for seed in opts.seeds:
            path = run_dir(arm, seed)
            args = json.loads((path / "metrics.json").read_text(encoding="utf-8"))["args"]
            tok = AutoTokenizer.from_pretrained(path)
            model = Tagger(args["model"]).to(device)
            model.load_state_dict(torch.load(path / "model.pt", map_location=device,
                                             weights_only=True))
            run = {}
            for name, recs in [("gold", gold), *devs.items()]:
                rows = features(recs, tok, args["max_len"], args["stride"], False)
                preds = predict(model, rows, len(recs), args["batch"], tok.pad_token_id, device,
                                False)
                run[name] = score(recs, preds)
                if name == "gold":
                    with open(OUT / f"gold_predictions_{arm}_s{seed}.jsonl", "w",
                              encoding="utf-8", newline="\n") as f:
                        for rec, spans in zip(recs, preds):
                            for s in spans:
                                s["text"] = rec["text"][s["start"]:s["end"]]
                            f.write(json.dumps({"id": rec["id"], "entities": spans},
                                               ensure_ascii=False) + "\n")
            results[f"{arm}_s{seed}"] = run
            print(f"{arm} seed {seed}: gold F1 {run['gold']['micro']['f1']:.4f}", flush=True)
    part = "" if opts.seeds == list(SEEDS) else "_seeds_" + "_".join(map(str, opts.seeds))
    (OUT / f"gold_scores{part}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    report(results, opts.seeds)


def report(results, seeds):
    def over_seeds(arm, get):
        values = [get(results[f"{arm}_s{seed}"]) for seed in seeds]
        spread = f" +- {stdev(values):.3f}" if len(values) > 1 else ""
        return f"{mean(values):.3f}{spread}"

    rows = {
        "gold micro F1": lambda r: r["gold"]["micro"]["f1"],
        "gold precision": lambda r: r["gold"]["micro"]["precision"],
        "gold recall": lambda r: r["gold"]["micro"]["recall"],
        "gold macro F1": lambda r: r["gold"]["macro_f1"],
        "assertion acc.": lambda r: r["gold"]["assertion_accuracy"],
        "dev F1, silver": lambda r: r["dev_silver"]["micro"]["f1"],
        "dev F1, rules": lambda r: r["dev_rules"]["micro"]["f1"],
    }
    labels = sorted(results[f"silver_s{seeds[0]}"]["gold"]["labels"])
    for label in labels:
        rows[f"  {label}"] = lambda r, x=label: r["gold"]["labels"][x]["f1"]
    for name in ("present", "absent", "possible", "history"):
        rows[f"  {name}"] = lambda r, x=name: r["gold"]["assertions"].get(x, {}).get("f1", 0.0)
    print(f"\nmean +- sample std over seeds {seeds}")
    print(f"{'':16}" + "".join(f"{arm:>22}" for arm in ARMS))
    for name, get in rows.items():
        print(f"{name:16}" + "".join(f"{over_seeds(arm, get):>22}" for arm in ARMS))
    best = max(ARMS, key=lambda a: mean(rows["dev F1, rules"](results[f"{a}_s{s}"]) for s in seeds))
    print(f"\nPicked by dev F1 (rules labels): {best}")


if __name__ == "__main__":
    main()
