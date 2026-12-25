"""
ReliefNet NLP — Training Script.

Fine-tunes the multi-task model on the generated corpus.

    python scripts/nlp/train.py --epochs 5

Saves the best checkpoint (by validation loss) to
backend/app/nlp/artifacts/ together with the label space it was trained
against, so inference can reconstruct the model exactly.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import sys
import time
from pathlib import Path
from typing import Dict, List

import numpy as np
import torch
from torch.utils.data import DataLoader

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.nlp.encoding import SmsDataset, collate, load_rows  # noqa: E402
from scripts.nlp.label_space import (  # noqa: E402
    HOUSEHOLD_SCALE,
    HOUSEHOLD_VALUES,
    LOCATION_NAMES,
    NEED_CATEGORIES,
    PEOPLE_SCALE,
    PEOPLE_VALUES,
    SEVERITY_CLASSES,
    TOKEN_LABELS,
)
from scripts.nlp.model import MultiTaskSmsModel, compute_loss  # noqa: E402

SPLITS_DIR = REPO_ROOT / "data" / "nlp" / "splits"
# The first model. The app now runs the one trained by scripts/nlp/train_sms.py and
# refuses these weights, so they are kept out of its folder.
ARTIFACTS_DIR = REPO_ROOT / "nlp-model.v1"
DEFAULT_MODEL = "csebuetnlp/banglabert"


class LengthGroupedSampler(torch.utils.data.Sampler):
    """
    Shuffle, then sort within megabatches by length.

    Attention cost is quadratic in sequence length, so padding every batch
    out to the corpus maximum wastes most of the CPU budget.  Sorting within
    large random windows keeps the ordering effectively random while making
    each batch's padded length close to its actual length.

    The window is deliberately large (50 batches) so the batches still mix
    examples, and the batch order is shuffled again afterwards.
    """

    def __init__(self, lengths: List[int], batch_size: int, mega: int = 50,
                 seed: int = 0):
        self.lengths = lengths
        self.batch_size = batch_size
        self.mega = max(mega, 1)
        self.seed = seed
        self.epoch = 0

    def __len__(self) -> int:
        return len(self.lengths)

    def __iter__(self):
        generator = torch.Generator()
        generator.manual_seed(self.seed + self.epoch)
        self.epoch += 1

        indices = torch.randperm(len(self.lengths), generator=generator).tolist()
        window = self.batch_size * self.mega
        batches: List[List[int]] = []
        for start in range(0, len(indices), window):
            chunk = indices[start:start + window]
            chunk.sort(key=lambda i: self.lengths[i])
            for bstart in range(0, len(chunk), self.batch_size):
                batches.append(chunk[bstart:bstart + self.batch_size])

        order = torch.randperm(len(batches), generator=generator).tolist()
        for idx in order:
            for sample in batches[idx]:
                yield sample


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def build_optimizer(model: torch.nn.Module, lr: float, weight_decay: float):
    """AdamW with no weight decay on bias and LayerNorm parameters."""
    no_decay = ["bias", "LayerNorm.weight"]
    grouped = [
        {
            "params": [
                p for n, p in model.named_parameters()
                if not any(nd in n for nd in no_decay)
            ],
            "weight_decay": weight_decay,
        },
        {
            "params": [
                p for n, p in model.named_parameters()
                if any(nd in n for nd in no_decay)
            ],
            "weight_decay": 0.0,
        },
    ]
    return torch.optim.AdamW(grouped, lr=lr, eps=1e-8)


def lr_lambda_factory(total_steps: int, warmup_ratio: float):
    warmup = max(1, int(total_steps * warmup_ratio))

    def fn(step: int) -> float:
        if step < warmup:
            return step / warmup
        progress = (step - warmup) / max(1, total_steps - warmup)
        return max(0.0, 0.5 * (1.0 + math.cos(math.pi * progress)))

    return fn


@torch.no_grad()
def evaluate(model, loader, device) -> Dict[str, float]:
    model.eval()
    totals = {"total": 0.0, "token": 0.0, "needs": 0.0, "severity": 0.0,
              "confidence": 0.0, "households": 0.0, "people": 0.0}
    n_batches = 0

    for batch in loader:
        batch = {k: v.to(device) for k, v in batch.items()}
        outputs = model(batch["input_ids"], batch["attention_mask"])
        losses = compute_loss(outputs, batch)
        for key in totals:
            totals[key] += float(losses[key].detach())
        n_batches += 1

    return {k: v / max(n_batches, 1) for k, v in totals.items()}


def save_checkpoint(model: MultiTaskSmsModel, path: Path) -> None:
    """
    Write a checkpoint atomically and only if the disk can hold it.

    Saving a 110M-parameter model straight onto a nearly full disk produces a
    truncated file and an opaque ``ios_base::badbit`` error.  This checks the
    free space first and writes to a temporary file that is renamed into
    place, so an interrupted save can never leave a corrupt checkpoint
    behind.
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    state = model.state_dict()
    needed = sum(
        value.numel() * value.element_size()
        for value in state.values()
        if hasattr(value, "numel")
    )
    # The temporary copy doubles the requirement during the write.
    required = needed * 2 + (32 * 1024 * 1024)

    try:
        free = shutil.disk_usage(path.parent).free
    except OSError:
        free = None
    if free is not None and free < required:
        raise RuntimeError(
            f"not enough disk space to save the checkpoint at {path}: "
            f"need ~{required / (1024 ** 3):.2f} GB, have "
            f"{free / (1024 ** 3):.2f} GB free"
        )

    tmp_path = path.with_suffix(path.suffix + ".tmp")
    torch.save(state, tmp_path)
    os.replace(tmp_path, path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--warmup-ratio", type=float, default=0.1)
    ap.add_argument("--max-length", type=int, default=96)
    ap.add_argument("--seed", type=int, default=20260226)
    ap.add_argument("--out", default=str(ARTIFACTS_DIR))
    ap.add_argument("--num-threads", type=int, default=0,
                    help="torch CPU threads; 0 leaves the default")
    args = ap.parse_args()

    if args.num_threads > 0:
        torch.set_num_threads(args.num_threads)

    set_seed(args.seed)
    device = torch.device("cpu")

    from transformers import AutoTokenizer

    print(f"loading tokenizer: {args.model}")
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    pad_id = tokenizer.pad_token_id or 0

    train_rows = load_rows(SPLITS_DIR / "train.jsonl")
    val_rows = load_rows(SPLITS_DIR / "validation.jsonl")
    print(f"train={len(train_rows)}  validation={len(val_rows)}")

    train_ds = SmsDataset(train_rows, tokenizer, max_length=args.max_length)
    val_ds = SmsDataset(val_rows, tokenizer, max_length=args.max_length)

    # Length-grouped batching: attention cost is quadratic in sequence
    # length, so padding every batch to the corpus maximum would waste most
    # of the CPU budget.
    train_lengths = [
        len(tokenizer(row["text"])["input_ids"]) for row in train_rows
    ]
    sampler = LengthGroupedSampler(
        train_lengths, batch_size=args.batch_size, seed=args.seed
    )

    train_loader = DataLoader(
        train_ds, batch_size=args.batch_size, sampler=sampler,
        collate_fn=lambda b: collate(b, pad_id),
    )
    val_loader = DataLoader(
        val_ds, batch_size=args.batch_size, shuffle=False,
        collate_fn=lambda b: collate(b, pad_id),
    )

    print(f"initialising model: {args.model}")
    model = MultiTaskSmsModel(args.model).to(device)

    total_params = sum(p.numel() for p in model.parameters())
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"parameters: {total_params/1e6:.1f}M total, {trainable/1e6:.1f}M trainable")

    optimizer = build_optimizer(model, args.lr, args.weight_decay)
    total_steps = len(train_loader) * args.epochs
    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lr_lambda_factory(total_steps, args.warmup_ratio)
    )

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    history: List[Dict] = []
    best_val = float("inf")
    best_epoch = -1

    for epoch in range(1, args.epochs + 1):
        model.train()
        running = {"total": 0.0, "token": 0.0, "needs": 0.0, "severity": 0.0,
                   "confidence": 0.0, "households": 0.0, "people": 0.0}
        n_batches = 0
        start = time.time()

        for step, batch in enumerate(train_loader, start=1):
            batch = {k: v.to(device) for k, v in batch.items()}
            outputs = model(batch["input_ids"], batch["attention_mask"])
            losses = compute_loss(outputs, batch)

            optimizer.zero_grad(set_to_none=True)
            losses["total"].backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()

            for key in running:
                running[key] += float(losses[key].detach())
            n_batches += 1

            if step % 50 == 0:
                elapsed = time.time() - start
                msg = "  ".join(
                    f"{k}={running[k]/n_batches:.3f}" for k in
                    ("total", "token", "needs", "severity")
                )
                print(
                    f"  epoch {epoch} step {step}/{len(train_loader)}  "
                    f"{msg}  ({elapsed:.0f}s)",
                    flush=True,
                )

        train_metrics = {k: v / max(n_batches, 1) for k, v in running.items()}
        val_metrics = evaluate(model, val_loader, device)
        epoch_time = time.time() - start

        print(
            f"epoch {epoch}: train_total={train_metrics['total']:.4f} "
            f"val_total={val_metrics['total']:.4f} "
            f"val_token={val_metrics['token']:.4f} "
            f"val_needs={val_metrics['needs']:.4f} "
            f"val_severity={val_metrics['severity']:.4f} "
            f"({epoch_time:.0f}s)",
            flush=True,
        )

        history.append({
            "epoch": epoch,
            "train": train_metrics,
            "validation": val_metrics,
            "seconds": epoch_time,
        })

        # Write the history after every epoch, not just at the end.  The
        # previous run was killed mid-epoch-3 and lost its entire history,
        # which left no record of what had actually been trained.
        with open(out_dir / "training_history.json", "w", encoding="utf-8") as fh:
            json.dump(history, fh, ensure_ascii=False, indent=2)

        if val_metrics["total"] < best_val:
            best_val = val_metrics["total"]
            best_epoch = epoch
            save_checkpoint(model, out_dir / "model_state.pt")
            print(f"  saved new best (val_total={best_val:.4f})", flush=True)

    # Persist the label space alongside the weights so inference can
    # reconstruct the exact model without re-deriving anything.
    meta = {
        "base_model": args.model,
        "max_length": args.max_length,
        "needs": NEED_CATEGORIES,
        "severity": SEVERITY_CLASSES,
        "token_labels": TOKEN_LABELS,
        "locations": LOCATION_NAMES,
        "household_scale": HOUSEHOLD_SCALE,
        "people_scale": PEOPLE_SCALE,
        "household_values": HOUSEHOLD_VALUES,
        "people_values": PEOPLE_VALUES,
        "quantity_head": "classification",
        "best_epoch": best_epoch,
        "best_val_total": best_val,
        "seed": args.seed,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "lr": args.lr,
    }
    with open(out_dir / "model_meta.json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
    with open(out_dir / "training_history.json", "w", encoding="utf-8") as fh:
        json.dump(history, fh, ensure_ascii=False, indent=2)

    print(f"\nbest epoch {best_epoch} with val_total={best_val:.4f}")
    print(f"artifacts written to {out_dir}")


if __name__ == "__main__":
    main()
