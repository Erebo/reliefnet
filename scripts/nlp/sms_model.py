"""
ReliefNet NLP — The SMS reading model.

One encoder with two heads:

  * tags: for each word piece, whether it names a place or is a number of
    families or people. The number itself is then read from the text, so any
    count works.
  * clues: for the whole message, independent yes/no facts (CLUES): the five
    needs, and whether people are trapped, in danger, ill or flooded.

Severity is not a head. It follows from the clues by the one definition in
backend/app/core/severity.py, so the model cannot disagree with it.
"""

from __future__ import annotations

from typing import Dict, List

import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import AutoConfig, AutoModel

from scripts.nlp.sms_data import CLUES, IGNORE, TAGS

ARCHITECTURE = "clues-v2"


class SmsModel(nn.Module):
    def __init__(self, base: str, pretrained: bool = True, vocab_size: int = 0):
        super().__init__()
        if pretrained:
            self.encoder = AutoModel.from_pretrained(base)
        else:
            config = AutoConfig.from_pretrained(base)
            if vocab_size:
                config.vocab_size = vocab_size
            self.encoder = AutoModel.from_config(config)
        hidden = self.encoder.config.hidden_size
        # Each clue looks for its own words in the message.
        self.clue_attention = nn.Linear(hidden, len(CLUES))
        self.clue_hidden = nn.Linear(hidden * 2, hidden)
        self.clue_out = nn.Linear(hidden, len(CLUES))
        self.tag_out = nn.Linear(hidden, len(TAGS))
        self.dropout = nn.Dropout(0.1)

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor):
        states = self.dropout(self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state)
        weights = self.clue_attention(states).masked_fill(attention_mask.unsqueeze(-1) == 0, -1e4).softmax(dim=1)
        found = torch.einsum("btc,bth->bch", weights, states)
        mask = attention_mask.unsqueeze(-1).to(states.dtype)
        mean = (states * mask).sum(1) / mask.sum(1)
        joined = torch.cat([found, mean.unsqueeze(1).expand_as(found)], dim=-1)
        features = self.dropout(torch.tanh(self.clue_hidden(joined)))
        clue_logits = (features * self.clue_out.weight).sum(-1) + self.clue_out.bias
        return self.tag_out(states), clue_logits


def loss_of(tag_logits, clue_logits, batch) -> torch.Tensor:
    tags = F.cross_entropy(tag_logits.flatten(0, 1), batch["tags"].flatten(), ignore_index=IGNORE)
    clues = F.binary_cross_entropy_with_logits(clue_logits, batch["clues"])
    return tags + 3 * clues


def collate(rows: List[Dict], pad_id: int) -> Dict[str, torch.Tensor]:
    longest = max(len(r["input_ids"]) for r in rows)
    pad = lambda values, fill: values + [fill] * (longest - len(values))  # noqa: E731
    return {
        "input_ids": torch.tensor([pad(r["input_ids"], pad_id) for r in rows]),
        "attention_mask": torch.tensor([pad([1] * len(r["input_ids"]), 0) for r in rows]),
        "tags": torch.tensor([pad(r["tags"], IGNORE) for r in rows]),
        "clues": torch.tensor([r["clues"] for r in rows]),
    }
