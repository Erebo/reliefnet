"""
ReliefNet NLP — Train the SMS reading model.

    python -m scripts.nlp.train_sms --base google/muril-base-cased --epochs 8 --out /path/outside/the/app

The best epoch is chosen on data/nlp/messages/dev.jsonl. test.jsonl is never
opened here; score it once, at the end, with scripts/nlp/score_sms.py.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import torch
from transformers import AutoTokenizer

from scripts.nlp.sms_data import CLUES, TAGS, Names, encode, epoch_messages, load_messages, read_message
from scripts.nlp.sms_model import ARCHITECTURE, SmsModel, collate, loss_of


@torch.no_grad()
def check(model, rows, pad_id, batch=32) -> dict:
    """F1 of each clue, and of the marked words."""
    model.eval()
    got = {c: [0, 0, 0] for c in CLUES}
    spans = {t: [0, 0, 0] for t in ("PLACE", "HOUSEHOLDS", "PEOPLE")}
    whole, loss = 0, 0.0
    for i in range(0, len(rows), batch):
        b = collate(rows[i:i + batch], pad_id)
        tags, clues = model(b["input_ids"], b["attention_mask"])
        loss += float(loss_of(tags, clues, b)) * len(b["clues"])
        yes, true = clues > 0, b["clues"] > 0.5
        whole += int((yes == true).all(1).sum())
        for j, c in enumerate(CLUES):
            for k, v in enumerate((yes[:, j] & true[:, j], yes[:, j] & ~true[:, j], ~yes[:, j] & true[:, j])):
                got[c][k] += int(v.sum())
        guess = tags.argmax(-1)
        for t in spans:
            ids = [n for n, name in enumerate(TAGS) if name.endswith(t)]
            keep = b["tags"] >= 0
            g = sum(guess == n for n in ids).bool() & keep
            w = sum(b["tags"] == n for n in ids).bool()
            for k, v in enumerate((g & w, g & ~w, ~g & w & keep)):
                spans[t][k] += int(v.sum())
    f1 = lambda c: round(2 * c[0] / max(1, 2 * c[0] + c[1] + c[2]), 3)  # noqa: E731
    out = {**{c: f1(v) for c, v in got.items()}, **{t: f1(v) for t, v in spans.items()}}
    return {"mean_f1": round(sum(out.values()) / len(out), 4), "all_clues_right": round(whole / len(rows), 4), "loss": round(loss / len(rows), 4), **out}


def save(model, tokenizer, out: Path, meta: dict) -> None:
    """Half precision on disk: a quarter of a gigabyte less, same answers."""
    out.mkdir(parents=True, exist_ok=True)
    state = {k: v.half() if v.is_floating_point() else v for k, v in model.state_dict().items()}
    torch.save(state, out / "model_state.pt.tmp")
    (out / "model_state.pt.tmp").replace(out / "model_state.pt")
    tokenizer.save_pretrained(out / "tokenizer")
    model.encoder.config.save_pretrained(out / "encoder")
    (out / "model_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True)
    ap.add_argument("--start-from", default="", help="weights folder of an earlier run to continue from")
    ap.add_argument("--out", default="")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--assembled", type=int, default=3500, help="assembled messages per epoch")
    ap.add_argument("--copies", type=int, default=2, help="varied copies of each written message per epoch")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr", type=float, default=4e-5)
    ap.add_argument("--max-length", type=int, default=128)
    ap.add_argument("--threads", type=int, default=6)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--freeze-embeddings", action="store_true")
    args = ap.parse_args()
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)

    tokenizer = AutoTokenizer.from_pretrained(args.base)
    pad = tokenizer.pad_token_id
    names = Names()
    written = [read_message(r) for r in load_messages("train")]
    dev = [encode(read_message(r), tokenizer, args.max_length) for r in load_messages("dev")]
    model = SmsModel(args.base)
    if args.start_from:
        state = torch.load(Path(args.start_from) / "model_state.pt", map_location="cpu", weights_only=True)
        model.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in state.items()})
    if args.freeze_embeddings:
        model.encoder.embeddings.word_embeddings.weight.requires_grad_(False)
    heads = [p for n, p in model.named_parameters() if not n.startswith("encoder.")]
    body = [p for n, p in model.named_parameters() if n.startswith("encoder.") and p.requires_grad]
    optimizer = torch.optim.AdamW([{"params": body, "lr": args.lr}, {"params": heads, "lr": args.lr * 10}], weight_decay=0.01)
    per_epoch = math.ceil((args.assembled + args.copies * len(written)) / args.batch)
    total = per_epoch * args.epochs
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: min((s + 1) / (0.08 * total), max(0.02, (total - s) / (0.92 * total))))
    print(f"{args.base}: {len(written)} written, {total} steps", flush=True)

    history, best = [], -1.0
    for epoch in range(1, args.epochs + 1):
        began = time.time()
        rows = [encode(m, tokenizer, args.max_length) for m in epoch_messages(written, names, rng, args.assembled, args.copies)]
        # Similar lengths together, so little time goes on padding.
        chunks = [sorted(rows[i:i + args.batch * 40], key=lambda r: len(r["input_ids"])) for i in range(0, len(rows), args.batch * 40)]
        batches = [c[i:i + args.batch] for c in chunks for i in range(0, len(c), args.batch)]
        rng.shuffle(batches)
        model.train()
        running = 0.0
        for step, rows in enumerate(batches, 1):
            b = collate(rows, pad)
            loss = loss_of(*model(b["input_ids"], b["attention_mask"]), b)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
            optimizer.step()
            schedule.step()
            optimizer.zero_grad(set_to_none=True)
            running += float(loss)
            if step % 50 == 0:
                print(f"  {epoch}: {step}/{len(batches)} loss {running / step:.3f} {time.time() - began:.0f}s", flush=True)
        scores = check(model, dev, pad)
        history.append({"epoch": epoch, "train_loss": round(running / len(batches), 4), "seconds": round(time.time() - began), "dev": scores})
        print(json.dumps(history[-1]), flush=True)
        if args.out and scores["mean_f1"] + scores["all_clues_right"] >= best:
            best = scores["mean_f1"] + scores["all_clues_right"]
            save(model, tokenizer, Path(args.out), {
                "architecture": ARCHITECTURE, "base_model": args.base, "max_length": args.max_length, "clues": CLUES, "tags": TAGS,
                "epoch": epoch, "dev": scores, **{k: getattr(args, k) for k in ("epochs", "assembled", "copies", "batch", "lr", "seed")},
            })
        if args.out:
            (Path(args.out) / "training_history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
