"""
ReliefNet NLP — Multi-task SMS Understanding Model.

Architecture
------------
A single shared BanglaBERT encoder with four task heads:

  1. Location span head  — token classification (BIO) over location
     mentions.  Predicting a *span* rather than a flat class is what lets
     the model resolve misspelled and transliterated place names: the
     encoder learns subword morphology, so "sonagj" and "সোনাগাজী" share
     evidence through their character pieces rather than needing to be
     matched as whole strings.
  2. Needs head          — multi-label classification over the five
     backend need categories.
  3. Severity head       — three-way classification.
  4. Quantity heads      — regression for households and people.

The encoder is pooled three ways and the poolings are concatenated before
the classification heads, so the needs and severity heads see the whole
message rather than only the location span.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import AutoConfig, AutoModel, PreTrainedModel

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.nlp.label_space import (
    CONFIDENCE_CLASSES,
    HOUSEHOLD_SCALE,
    HOUSEHOLD_VALUES,
    LOCATION_NAMES,
    NEED_CATEGORIES,
    PEOPLE_SCALE,
    PEOPLE_VALUES,
    SEVERITY_CLASSES,
    TOKEN_LABELS,
)


@dataclass
class NLUOutputs:
    """Raw model outputs for one batch."""

    token_logits: torch.Tensor        # (B, T, n_token_labels)
    needs_logits: torch.Tensor        # (B, n_needs)
    severity_logits: torch.Tensor     # (B, n_severity)
    households: torch.Tensor          # (B,)
    people: torch.Tensor              # (B,)
    households_logits: torch.Tensor   # (B, n_household_values)
    people_logits: torch.Tensor       # (B, n_people_values)
    confidence_logits: torch.Tensor   # (B, n_confidence)


class MultiTaskSmsModel(nn.Module):
    """BanglaBERT encoder + four task heads."""

    def __init__(
        self,
        model_name: str = "csebuetnlp/banglabert",
        n_token_labels: int = len(TOKEN_LABELS),
        n_needs: int = len(NEED_CATEGORIES),
        n_severity: int = len(SEVERITY_CLASSES),
        n_confidence: int = len(CONFIDENCE_CLASSES),
        dropout: float = 0.1,
    ):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(model_name)
        hidden = self.encoder.config.hidden_size
        # The sentence-level heads consume mean + max + span poolings.
        pooled_size = hidden * 3

        self.token_head = nn.Linear(hidden, n_token_labels)
        self.needs_head = nn.Linear(pooled_size, n_needs)
        self.severity_head = nn.Linear(pooled_size, n_severity)
        self.confidence_head = nn.Linear(pooled_size, n_confidence)
        self.households_head = nn.Linear(pooled_size, 1)
        self.people_head = nn.Linear(pooled_size, 1)

        # The quantity heads are classifiers over the discrete value sets
        # rather than free regressions.  A regression has to land on the
        # exact integer the message stated, which it does only by accident;
        # a classifier picks the stated value, so the mapping back to an
        # integer is exact by construction.
        self.households_class_head = nn.Linear(
            pooled_size, len(HOUSEHOLD_VALUES)
        )
        self.people_class_head = nn.Linear(pooled_size, len(PEOPLE_VALUES))

        self.dropout = nn.Dropout(dropout)

    # -- pooling helpers ----------------------------------------------------
    @staticmethod
    def _mean_pool(hidden: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        """Mean over real (non-padding) tokens."""
        mask = mask.unsqueeze(-1).to(hidden.dtype)
        summed = (hidden * mask).sum(dim=1)
        count = mask.sum(dim=1).clamp(min=1e-9)
        return summed / count

    @staticmethod
    def _max_pool(hidden: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        """Max over real tokens; padding is pushed very low before the max."""
        neg_inf = torch.finfo(hidden.dtype).min
        masked = hidden.masked_fill(~mask.unsqueeze(-1).bool(), neg_inf)
        return masked.max(dim=1).values

    @staticmethod
    def _span_pool(
        hidden: torch.Tensor,
        token_logits: torch.Tensor,
        mask: torch.Tensor,
    ) -> torch.Tensor:
        """
        Pool the tokens the location head believes belong to a location.

        A soft attention over the BIO log-probabilities of the B-LOC and
        I-LOC classes gives a representation centred on the predicted
        location mention, which is what the needs/severity heads need when
        the location is what qualifies the message.
        """
        loc_probs = torch.softmax(token_logits, dim=-1)[..., 2:4].sum(dim=-1)
        loc_probs = loc_probs * mask.to(loc_probs.dtype)
        weights = loc_probs / loc_probs.sum(dim=1, keepdim=True).clamp(min=1e-9)
        return (hidden * weights.unsqueeze(-1)).sum(dim=1)

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
        token_type_ids: Optional[torch.Tensor] = None,
    ) -> NLUOutputs:
        kwargs = {"input_ids": input_ids, "attention_mask": attention_mask}
        if token_type_ids is not None:
            kwargs["token_type_ids"] = token_type_ids

        outputs = self.encoder(**kwargs)
        hidden = outputs.last_hidden_state          # (B, T, H)

        # The token head stays per-token: it is a span labeller.
        token_logits = self.dropout(self.token_head(hidden))

        # The sentence-level heads operate on a pooled representation.
        # Three poolings are concatenated so the heads can see both the
        # overall message and the location mention specifically.
        mean_pool = self._mean_pool(hidden, attention_mask)
        max_pool = self._max_pool(hidden, attention_mask)
        span_pool = self._span_pool(hidden, token_logits, attention_mask)
        pooled = torch.cat([mean_pool, max_pool, span_pool], dim=-1)

        needs_logits = self.dropout(self.needs_head(pooled))
        severity_logits = self.dropout(self.severity_head(pooled))
        confidence_logits = self.dropout(self.confidence_head(pooled))
        households = self.households_head(pooled).squeeze(-1)
        people = self.people_head(pooled).squeeze(-1)
        households_logits = self.households_class_head(pooled)
        people_logits = self.people_class_head(pooled)

        return NLUOutputs(
            token_logits=token_logits,
            needs_logits=needs_logits,
            severity_logits=severity_logits,
            households=households,
            people=people,
            households_logits=households_logits,
            people_logits=people_logits,
            confidence_logits=confidence_logits,
        )

    # -- inference helpers ---------------------------------------------------
    @staticmethod
    def predict_quantities(
        households: torch.Tensor, people: torch.Tensor
    ):
        """Map normalised regression outputs back to integer counts."""
        return (
            torch.clamp(households * HOUSEHOLD_SCALE, min=0.0).round().long(),
            torch.clamp(people * PEOPLE_SCALE, min=0.0).round().long(),
        )

    @staticmethod
    def predict_quantities_from_logits(
        households_logits: torch.Tensor, people_logits: torch.Tensor
    ):
        """
        Map quantity class logits onto the discrete value sets.

        The argmax index is looked up in the shared vocabulary, so a
        prediction is always exactly one of the stated values rather than
        an approximation of it.
        """
        hh_idx = households_logits.argmax(dim=-1)
        ppl_idx = people_logits.argmax(dim=-1)
        households = torch.tensor(
            [HOUSEHOLD_VALUES[int(i)] for i in hh_idx],
            dtype=torch.long,
            device=households_logits.device,
        )
        people = torch.tensor(
            [PEOPLE_VALUES[int(i)] for i in ppl_idx],
            dtype=torch.long,
            device=people_logits.device,
        )
        return households, people

    @torch.no_grad()
    def predict(self, input_ids: torch.Tensor, attention_mask: torch.Tensor):
        """Run inference and return probability distributions and counts."""
        was_training = self.training
        self.eval()
        try:
            out = self(input_ids, attention_mask)
        finally:
            if was_training:
                self.train()
        households, people = self.predict_quantities_from_logits(
            out.households_logits, out.people_logits
        )
        return {
            "token_logits": out.token_logits,
            "needs_probs": torch.softmax(out.needs_logits, dim=-1),
            "severity_probs": torch.softmax(out.severity_logits, dim=-1),
            "confidence_probs": torch.softmax(out.confidence_logits, dim=-1),
            "households": households,
            "people": people,
            "households_probs": torch.softmax(out.households_logits, dim=-1),
            "people_probs": torch.softmax(out.people_logits, dim=-1),
        }


# ---------------------------------------------------------------------------
# Loss
# ---------------------------------------------------------------------------
def compute_loss(
    outputs: NLUOutputs,
    batch: Dict[str, torch.Tensor],
    location_weight: float = 1.0,
    needs_weight: float = 1.0,
    severity_weight: float = 1.0,
    quantity_weight: float = 0.5,
    confidence_weight: float = 0.3,
) -> Dict[str, torch.Tensor]:
    """
    Sum of the per-task losses.

    The location token loss is masked to real tokens only, and the needs
    loss is a per-label binary cross-entropy so that "no needs detected"
    and "three needs detected" are both representable.
    """
    labels = batch["token_labels"]
    loss_fct = nn.CrossEntropyLoss(ignore_index=-100)

    token_loss = loss_fct(
        outputs.token_logits.view(-1, outputs.token_logits.size(-1)),
        labels.view(-1),
    )

    needs_targets = batch["needs_labels"].float()
    needs_loss = F.binary_cross_entropy_with_logits(
        outputs.needs_logits, needs_targets
    )

    severity_loss = F.cross_entropy(
        outputs.severity_logits, batch["severity_labels"]
    )

    confidence_loss = F.cross_entropy(
        outputs.confidence_logits, batch["confidence_labels"]
    )

    # The quantity heads are classifiers over the discrete value sets, so
    # their loss is a cross-entropy against the index of the stated count.
    # Examples where no count was stated are masked out entirely rather
    # than being trained towards a zero class.
    hh_mask = batch["has_households"].float()
    hh_targets = batch["household_class_labels"].long()
    hh_per_example = F.cross_entropy(
        outputs.households_logits, hh_targets, reduction="none"
    )
    hh_loss = (hh_per_example * hh_mask).sum() / hh_mask.sum().clamp(min=1.0)

    ppl_mask = batch["has_people"].float()
    ppl_targets = batch["people_class_labels"].long()
    ppl_per_example = F.cross_entropy(
        outputs.people_logits, ppl_targets, reduction="none"
    )
    ppl_loss = (ppl_per_example * ppl_mask).sum() / ppl_mask.sum().clamp(min=1.0)

    total = (
        location_weight * token_loss
        + needs_weight * needs_loss
        + severity_weight * severity_loss
        + quantity_weight * (hh_loss + ppl_loss)
        + confidence_weight * confidence_loss
    )

    return {
        "total": total,
        "token": token_loss.detach(),
        "needs": needs_loss.detach(),
        "severity": severity_loss.detach(),
        "confidence": confidence_loss.detach(),
        "households": hh_loss.detach(),
        "people": ppl_loss.detach(),
    }
