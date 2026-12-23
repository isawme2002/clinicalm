"""Train the BERT baseline: entity tags, plus an assertion for each PROBLEM.

    python scripts/train_ner.py                          # train.jsonl -> models/bert_ner_v1/
    python scripts/train_ner.py --limit 64 --epochs 1 --out models/smoke

Dev scores are against silver labels: they show that training works, not how good the model is.
The gold pool is never used here.
"""
import argparse
import csv
import json
import math
import random
import sys
import time
from pathlib import Path

import torch
from torch import nn
from torch.nn.functional import cross_entropy
from torch.nn.utils.rnn import pad_sequence
from transformers import AutoModel, AutoTokenizer, get_linear_schedule_with_warmup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from clinicalm.ner import ASSERTION_LIST, IGNORE, TAGS, decode, encode, score  # noqa: E402

SPLIT = ROOT / "data/generated/split_v1"


class Tagger(nn.Module):
    def __init__(self, name):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(name, add_pooling_layer=False, dtype=torch.float32)
        hidden = self.encoder.config.hidden_size
        self.dropout = nn.Dropout(0.1)
        self.tag_head = nn.Linear(hidden, len(TAGS))
        self.assertion_head = nn.Linear(hidden, len(ASSERTION_LIST))

    def forward(self, input_ids, attention_mask):
        h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        h = self.dropout(h)
        return self.tag_head(h), self.assertion_head(h)


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def check_not_held_out(path, recs):
    """Stop if the training file holds gold-pool or dev notes."""
    manifest = SPLIT / "manifest.csv"
    if not manifest.exists():
        sys.exit(f"{manifest} is missing; run scripts/split.py first")
    with open(manifest, encoding="utf-8", newline="") as f:
        held = {r["id"] for r in csv.DictReader(f) if r["split"] != "train"}
    bad = [r["id"] for r in recs if r["id"] in held]
    if bad:
        sys.exit(f"{path}: {len(bad)} notes are held out in {manifest}, e.g. {bad[0]}")


def features(recs, tok, max_len, stride, mask_repeats):
    """One row per window; a note longer than `max_len` subtokens gives overlapping windows."""
    rows = []
    for i, rec in enumerate(recs):
        enc = tok(rec["text"], truncation=True, max_length=max_len, stride=stride,
                  return_overflowing_tokens=True, return_offsets_mapping=True)
        for ids, offsets in zip(enc["input_ids"], enc["offset_mapping"]):
            tags, assertions = encode(offsets, rec, mask_repeats)
            rows.append({"note": i, "ids": ids, "offsets": offsets, "tags": tags,
                         "assertions": assertions})
    return rows


def batches(rows, size, pad_id, device, rng=None):
    order = list(range(len(rows)))
    if rng:
        rng.shuffle(order)
    for k in range(0, len(order), size):
        chunk = [rows[i] for i in order[k:k + size]]

        def pad(key, value):
            return pad_sequence([torch.tensor(r[key]) for r in chunk], batch_first=True,
                                padding_value=value).to(device)

        ids = pad("ids", pad_id)
        mask = pad_sequence([torch.ones(len(r["ids"]), dtype=torch.long) for r in chunk],
                            batch_first=True).to(device)
        yield chunk, ids, mask, pad("tags", IGNORE), pad("assertions", IGNORE)


@torch.no_grad()
def predict(model, rows, n_notes, size, pad_id, device, amp):
    """Spans for each note. Where windows overlap, the earlier window's spans are kept."""
    model.eval()
    out = [[] for _ in range(n_notes)]
    for chunk, ids, mask, _, _ in batches(rows, size, pad_id, device):
        with torch.autocast(device.type, enabled=amp):
            tags, assertions = model(ids, mask)
        tags, assertions = tags.argmax(-1).tolist(), assertions.argmax(-1).tolist()
        for r, t, a in zip(chunk, tags, assertions):
            spans = out[r["note"]]
            end = max((s["end"] for s in spans), default=0)
            spans += [s for s in decode(r["offsets"], t, a) if s["start"] >= end]
    return out


def report(m):
    print(f"{'':12}{'P':>7}{'R':>7}{'F1':>7}{'gold':>7}")
    rows = list(m["labels"].items()) + [("all (micro)", m["micro"])]
    for name, v in rows:
        print(f"{name:12}{v['precision']:7.3f}{v['recall']:7.3f}{v['f1']:7.3f}{v['gold']:7}")
    print(f"macro F1 {m['macro_f1']:.3f}; assertion accuracy on found PROBLEMs "
          f"{m['assertion_accuracy']:.3f}")
    for name, v in m["assertions"].items():
        print(f"  {name:10}{v['precision']:7.3f}{v['recall']:7.3f}{v['f1']:7.3f}{v['gold']:7}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default=str(SPLIT / "train.jsonl"))
    ap.add_argument("--dev", default=str(SPLIT / "dev.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "models/bert_ner_v1"))
    ap.add_argument("--model", default="google-bert/bert-base-cased")
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--max-len", type=int, default=512)
    ap.add_argument("--stride", type=int, default=64)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--limit", type=int, help="use only the first N notes of each file (smoke test)")
    ap.add_argument("--amp", action="store_true",
                    help="16-bit maths; about 5x slower than full precision on a GTX 1650")
    ap.add_argument("--no-mask-repeats", action="store_true",
                    help="treat untagged repeats of a tagged term as outside any entity")
    args = ap.parse_args()

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    amp = device.type == "cuda" and args.amp

    train, dev = load(args.train), load(args.dev)
    check_not_held_out(args.train, train)
    if args.limit:
        train, dev = train[:args.limit], dev[:args.limit]
    tok = AutoTokenizer.from_pretrained(args.model)
    train_rows = features(train, tok, args.max_len, args.stride, not args.no_mask_repeats)
    dev_rows = features(dev, tok, args.max_len, args.stride, False)
    longest = max(len(r["ids"]) for r in train_rows + dev_rows)
    print(f"{device}, amp {amp}; train {len(train)} notes ({len(train_rows)} windows), "
          f"dev {len(dev)}; longest window {longest} subtokens", flush=True)

    model = Tagger(args.model).to(device)
    steps = math.ceil(len(train_rows) / args.batch) * args.epochs
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    schedule = get_linear_schedule_with_warmup(opt, steps // 10, steps)
    scaler = torch.amp.GradScaler(device.type, enabled=amp)
    rng = random.Random(args.seed)
    history, start = [], time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        total = n = 0
        for _, ids, mask, tags, assertions in batches(train_rows, args.batch, tok.pad_token_id,
                                                      device, rng):
            with torch.autocast(device.type, enabled=amp):
                tag_logits, assertion_logits = model(ids, mask)
                loss = cross_entropy(tag_logits.flatten(0, 1), tags.flatten())
                # A batch may hold no PROBLEM, and the mean over nothing is NaN.
                if (assertions != IGNORE).any():
                    loss = loss + cross_entropy(assertion_logits.flatten(0, 1),
                                                assertions.flatten())
            if not torch.isfinite(loss):
                sys.exit(f"loss is {loss.item()} in epoch {epoch}; try without --amp")
            opt.zero_grad()
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            schedule.step()
            total += loss.item()
            n += 1
        preds = predict(model, dev_rows, len(dev), args.batch, tok.pad_token_id, device, amp)
        m = score(dev, preds)
        history.append({"epoch": epoch, "loss": total / n, "dev_micro_f1": m["micro"]["f1"],
                        "dev_macro_f1": m["macro_f1"],
                        "dev_assertion_accuracy": m["assertion_accuracy"]})
        print(f"epoch {epoch}: loss {total / n:.3f}, dev F1 {m['micro']['f1']:.3f}, assertion "
              f"{m['assertion_accuracy']:.3f}, {time.time() - start:.0f} s", flush=True)

    # The last epoch is kept: picking the best one on silver dev labels would mean little.
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), out / "model.pt")
    tok.save_pretrained(out)
    peak = torch.cuda.max_memory_allocated() / 2**30 if device.type == "cuda" else 0
    run = {"args": vars(args), "tags": TAGS, "assertions": ASSERTION_LIST,
           "train_notes": len(train), "dev_notes": len(dev), "seconds": round(time.time() - start),
           "peak_gpu_gib": round(peak, 2), "history": history, "dev": m}
    (out / "metrics.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
    with open(out / "dev_predictions.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for rec, spans in zip(dev, preds):
            for s in spans:
                s["text"] = rec["text"][s["start"]:s["end"]]
            f.write(json.dumps({"id": rec["id"], "entities": spans}, ensure_ascii=False) + "\n")
    report(m)
    print(f"{run['seconds']} s, peak GPU memory {run['peak_gpu_gib']} GiB -> {out}")


if __name__ == "__main__":
    main()
