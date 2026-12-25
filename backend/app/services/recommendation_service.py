"""
ReliefNet — Resource Recommendation.

Matches a sector's outstanding need against the inventory that relief
providers actually hold, and returns a ranked shortlist of who can supply
what.

Two things make this more than a lookup:

  * The double-entry ledger is respected.  A provider can only be
    recommended for what is genuinely *available* (available - reserved),
    not for its nominal stock, so two squads are not recommended to the same
    sector on the strength of the same crates.
  * Geographic coverage counts.  A provider that does not operate in the
    target upazila is ranked below one that does, even if it holds more
    stock, because a convoy still has to reach the sector.

Every recommendation carries the reasoning behind it, so an operator can
see why one provider was picked over another.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from sqlalchemy.orm import Session

from backend.app.models.enums import ReportStatus, ResourceCategory
from backend.app.models.provider import ReliefProvider
from backend.app.models.report import CommunityReport

# How the platform's need vocabulary maps onto ledger resource categories.
# Keys are normalised to lowercase so variants across SMS, seed data, and UI
# ("Drinking Water", "Clean Water", "Rescue Boat", "Boat Evacuation") never get dropped.
NEED_TO_CATEGORY = {
    "food": ResourceCategory.FOOD,
    "dry food": ResourceCategory.FOOD,
    "emergency food": ResourceCategory.FOOD,
    "ration": ResourceCategory.FOOD,
    "rice": ResourceCategory.FOOD,
    "water": ResourceCategory.WATER,
    "clean water": ResourceCategory.WATER,
    "drinking water": ResourceCategory.WATER,
    "purified water": ResourceCategory.WATER,
    "medicine": ResourceCategory.MEDICINE,
    "medical": ResourceCategory.MEDICINE,
    "first aid": ResourceCategory.MEDICINE,
    "saline": ResourceCategory.MEDICINE,
    "hygiene": ResourceCategory.HYGIENE,
    "hygiene kit": ResourceCategory.HYGIENE,
    "hygiene kits": ResourceCategory.HYGIENE,
    "shelter": ResourceCategory.SHELTER,
    "tent": ResourceCategory.SHELTER,
    "tarp": ResourceCategory.SHELTER,
    "tarpaulin": ResourceCategory.SHELTER,
    "boat": ResourceCategory.BOAT,
    "boat rescue": ResourceCategory.BOAT,
    "rescue boat": ResourceCategory.BOAT,
    "boat evacuation": ResourceCategory.BOAT,
}


def resolve_need_category(raw_need: str) -> Optional[ResourceCategory]:
    """Map a free-form need label onto a canonical ResourceCategory."""
    key = " ".join(raw_need.strip().lower().split())
    if not key:
        return None
    direct = NEED_TO_CATEGORY.get(key)
    if direct is not None:
        return direct
    if "water" in key:
        return ResourceCategory.WATER
    if "boat" in key or "rescue" in key or "evacuat" in key:
        return ResourceCategory.BOAT
    if "food" in key or "ration" in key or "rice" in key:
        return ResourceCategory.FOOD
    if "med" in key or "saline" in key or "doctor" in key:
        return ResourceCategory.MEDICINE
    if "hygiene" in key or "sanit" in key:
        return ResourceCategory.HYGIENE
    if "shelter" in key or "tent" in key or "tarp" in key:
        return ResourceCategory.SHELTER
    return None

# People per household, used to turn a household count into a supply target.
PEOPLE_PER_HOUSEHOLD = 4

# Per-category supply targets expressed per household.
REQUIREMENT_PER_HOUSEHOLD = {
    ResourceCategory.FOOD: 1.0,
    ResourceCategory.WATER: 3.0,
    ResourceCategory.MEDICINE: 0.25,
    ResourceCategory.HYGIENE: 0.25,
    ResourceCategory.SHELTER: 0.5,
    ResourceCategory.BOAT: 0.02,
}


@dataclass
class CategoryNeed:
    """What a sector needs, per resource category."""

    category: ResourceCategory
    households: int
    required_quantity: int
    reported_by: int = 0

    def to_dict(self) -> Dict[str, object]:
        return {
            "category": self.category.value,
            "households": self.households,
            "required_quantity": self.required_quantity,
            "reported_by": self.reported_by,
        }


@dataclass
class ProviderMatch:
    """A provider ranked for a sector, with the reason it was or was not chosen."""

    provider_id: int
    provider_name: str
    provider_type: str
    phone: str
    rank: int
    score: float
    in_operating_area: bool
    matched_categories: List[str] = field(default_factory=list)
    shortfall: Dict[str, int] = field(default_factory=dict)
    reasoning: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "provider_type": self.provider_type,
            "phone": self.phone,
            "rank": self.rank,
            "score": round(self.score, 1),
            "in_operating_area": self.in_operating_area,
            "matched_categories": self.matched_categories,
            "shortfall": self.shortfall,
            "reasoning": self.reasoning,
        }


def _parse_needs(need_type: Optional[str]) -> List[str]:
    if not need_type:
        return []
    return [n.strip() for n in need_type.split(",") if n.strip()]


def _operating_upazilas(provider: ReliefProvider) -> Set[str]:
    raw = provider.operating_upazilas
    if not raw:
        return set()
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return set()
    if isinstance(parsed, list):
        return {str(p).strip().lower() for p in parsed}
    return set()


def sector_requirements(db: Session, upazila: str) -> List[CategoryNeed]:
    """
    Work out what an upazila needs, from its open community reports.

    Only reports that are not yet assigned contribute, so a sector that has
    already been served is not asked for the same aid twice.
    """
    reports = (
        db.query(CommunityReport)
        .filter(
            CommunityReport.upazila.ilike(upazila),
            CommunityReport.assignment_id.is_(None),
            CommunityReport.status.in_(
                [
                    ReportStatus.UNVERIFIED,
                    ReportStatus.PENDING_VERIFICATION,
                    ReportStatus.VERIFIED,
                    ReportStatus.PARTIALLY_VERIFIED,
                ]
            ),
        )
        .all()
    )

    households_by_category: Dict[ResourceCategory, int] = {}
    reports_by_category: Dict[ResourceCategory, int] = {}

    for report in reports:
        if report.households_affected and report.households_affected > 0:
            hh = report.households_affected
        elif report.people_affected and report.people_affected > 0:
            hh = max(1, math.ceil(report.people_affected / PEOPLE_PER_HOUSEHOLD))
        else:
            hh = 0
        seen_categories: Set[ResourceCategory] = set()
        for need in _parse_needs(report.need_type):
            category = resolve_need_category(need)
            if category is None or category in seen_categories:
                continue
            seen_categories.add(category)
            households_by_category[category] = (
                households_by_category.get(category, 0) + hh
            )
            reports_by_category[category] = reports_by_category.get(category, 0) + 1

    requirements: List[CategoryNeed] = []
    for category, households in households_by_category.items():
        per_household = REQUIREMENT_PER_HOUSEHOLD.get(category, 0.0)
        required = int(round(households * per_household))
        if required <= 0:
            required = 1
        requirements.append(
            CategoryNeed(
                category=category,
                households=households,
                required_quantity=required,
                reported_by=reports_by_category.get(category, 0),
            )
        )

    requirements.sort(key=lambda r: r.required_quantity, reverse=True)
    return requirements


def recommend_providers(
    db: Session, upazila: str, limit: int = 5
) -> List[ProviderMatch]:
    """
    Rank providers for a sector's outstanding needs.

    Ranking favours, in order: providers who operate in the sector, who can
    cover more of the requirement, and who hold more available stock.
    """
    requirements = sector_requirements(db, upazila)
    if not requirements:
        return []

    required_by_category = {r.category: r.required_quantity for r in requirements}
    target_lower = upazila.strip().lower()

    providers = (
        db.query(ReliefProvider)
        .filter(
            ReliefProvider.is_available.is_(True),
            ReliefProvider.is_verified.is_(True),
        )
        .all()
    )

    matches: List[ProviderMatch] = []

    for provider in providers:
        available: Dict[ResourceCategory, int] = {}
        for resource in provider.resources:
            # The double-entry ledger: only genuinely unreserved stock counts.
            free = resource.available_qty - resource.reserved_qty
            if free > 0:
                available[resource.category] = available.get(resource.category, 0) + free

        if not available:
            continue

        in_area = target_lower in _operating_upazilas(provider)

        matched: List[str] = []
        shortfall: Dict[str, int] = {}
        covered = 0

        for category, required in required_by_category.items():
            if category not in available:
                continue
            matched.append(category.value)
            supplied = min(available[category], required)
            covered += supplied
            remaining = required - supplied
            if remaining > 0:
                shortfall[category.value] = remaining

        if not matched:
            continue

        total_required = sum(required_by_category.values())
        coverage = covered / total_required if total_required else 0.0

        # Coverage dominates; operating-area presence breaks ties.
        score = coverage * 100.0 + (25.0 if in_area else 0.0)
        if in_area and not shortfall:
            score += 15.0

        if in_area:
            reasoning = (
                f"Operates in {upazila} and can cover "
                f"{coverage:.0%} of the outstanding requirement"
            )
        else:
            reasoning = (
                f"Does not list {upazila} in its operating area but holds "
                f"matching stock ({coverage:.0%} coverage)"
            )
        if shortfall:
            reasoning += f"; short by {sum(shortfall.values())} units overall"

        matches.append(
            ProviderMatch(
                provider_id=provider.id,
                provider_name=provider.name,
                provider_type=provider.type.value,
                phone=provider.phone or "",
                rank=0,
                score=score,
                in_operating_area=in_area,
                matched_categories=matched,
                shortfall=shortfall,
                reasoning=reasoning,
            )
        )

    matches.sort(key=lambda m: m.score, reverse=True)
    for index, match in enumerate(matches, start=1):
        match.rank = index

    return matches[:limit]


def coverage_summary(db: Session, upazila: str) -> Dict[str, object]:
    """
    Summarise whether a sector's requirement can be met by available stock.

    This is the number an operator actually wants: not "3 providers can
    help" but "we are short 40 food packages across the whole fleet".
    """
    requirements = sector_requirements(db, upazila)
    if not requirements:
        return {
            "upazila": upazila,
            "total_required": 0,
            "total_available": 0,
            "unmet_categories": [],
            "fully_covered": True,
        }

    fleet_available: Dict[ResourceCategory, int] = {}
    for provider in (
        db.query(ReliefProvider)
        .filter(
            ReliefProvider.is_available.is_(True),
            ReliefProvider.is_verified.is_(True),
        )
        .all()
    ):
        for resource in provider.resources:
            free = resource.available_qty - resource.reserved_qty
            if free > 0:
                fleet_available[resource.category] = (
                    fleet_available.get(resource.category, 0) + free
                )

    total_required = 0
    total_available = 0
    unmet = []
    for req in requirements:
        total_required += req.required_quantity
        have = fleet_available.get(req.category, 0)
        total_available += min(have, req.required_quantity)
        if have < req.required_quantity:
            unmet.append(
                {
                    "category": req.category.value,
                    "required": req.required_quantity,
                    "available": have,
                    "shortfall": req.required_quantity - have,
                }
            )

    return {
        "upazila": upazila,
        "total_required": total_required,
        "total_available": total_available,
        "unmet_categories": unmet,
        "fully_covered": not unmet,
    }
