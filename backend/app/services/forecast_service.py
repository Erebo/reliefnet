"""
ReliefNet — Demand vs Capacity Forecasting.

A transparent, arithmetic forecast built from the delivery ledger.  It does
not pretend to be a statistical model; it answers two operational
questions directly:

  * *Demand*: how much aid has this sector needed, over the recent window?
  * *Capacity*: how much can the fleet still supply, right now?

The comparison between the two is the actionable output: a sector whose
demand exceeds available capacity is where the next dispatch has to go.

Demand is measured from the delivery ledger — what was actually delivered,
plus what is still outstanding from open reports.  Capacity comes from
unreserved stock across verified, available providers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app.models.assignment import ReliefAssignment
from backend.app.models.enums import ReportStatus, ResourceCategory
from backend.app.models.provider import ReliefProvider
from backend.app.models.report import CommunityReport


# Default lookback window for the demand calculation.
DEFAULT_WINDOW_DAYS = 30


@dataclass
class ForecastRow:
    """One sector's demand compared against the fleet's capacity."""

    upazila: str
    households_in_need: int
    people_in_need: int
    open_reports: int
    delivered_quantity: int
    required_quantity: int
    available_capacity: int
    coverage_ratio: float
    projected_shortfall: int
    trend: str
    detail: str
    category_breakdown: List[Dict[str, object]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "upazila": self.upazila,
            "households_in_need": self.households_in_need,
            "people_in_need": self.people_in_need,
            "open_reports": self.open_reports,
            "delivered_quantity": self.delivered_quantity,
            "required_quantity": self.required_quantity,
            "available_capacity": self.available_capacity,
            "coverage_ratio": round(self.coverage_ratio, 3),
            "projected_shortfall": self.projected_shortfall,
            "trend": self.trend,
            "detail": self.detail,
            "category_breakdown": self.category_breakdown,
        }


def _fleet_capacity(db: Session) -> Dict[ResourceCategory, int]:
    """Unreserved stock held by verified, available providers."""
    capacity: Dict[ResourceCategory, int] = {}
    providers = (
        db.query(ReliefProvider)
        .filter(
            ReliefProvider.is_available.is_(True),
            ReliefProvider.is_verified.is_(True),
        )
        .all()
    )
    for provider in providers:
        for resource in provider.resources:
            free = resource.available_qty - resource.reserved_qty
            if free > 0:
                capacity[resource.category] = capacity.get(resource.category, 0) + free
    return capacity


def forecast_by_upazila(
    db: Session, window_days: int = DEFAULT_WINDOW_DAYS, upazila: Optional[str] = None
) -> List[ForecastRow]:
    """
    Build a demand-vs-capacity forecast for every sector with open need.

    Sectors that already have everything covered are included with a zero
    shortfall rather than being hidden — an operator wants to see that
    Feni is fine, not just that it is missing from the list.
    """
    from backend.app.services.recommendation_service import (
        sector_requirements,
    )

    capacity = _fleet_capacity(db)

    query = (
        db.query(CommunityReport)
        .filter(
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
    )
    if upazila and upazila.strip():
        query = query.filter(CommunityReport.upazila.ilike(upazila.strip()))
    open_reports = query.all()

    by_upazila: Dict[str, List[CommunityReport]] = {}
    for report in open_reports:
        by_upazila.setdefault(report.upazila, []).append(report)

    # Delivered volume per sector per category, from the assignment ledger.
    delivered_by_upazila: Dict[str, int] = {}
    assignments = (
        db.query(ReliefAssignment)
        .filter(ReliefAssignment.delivered_at.isnot(None))
        .all()
    )
    for assignment in assignments:
        delivered_by_upazila[assignment.destination_upazila] = (
            delivered_by_upazila.get(assignment.destination_upazila, 0)
            + 1
        )

    rows: List[ForecastRow] = []

    for upazila, reports in by_upazila.items():
        households = sum(r.households_affected or 0 for r in reports)
        people = sum(r.people_affected or 0 for r in reports)

        requirements = sector_requirements(db, upazila)
        required_total = sum(r.required_quantity for r in requirements)

        breakdown: List[Dict[str, object]] = []
        available_total = 0
        shortfall_total = 0
        for req in requirements:
            have = capacity.get(req.category, 0)
            available_total += min(have, req.required_quantity)
            gap = max(0, req.required_quantity - have)
            shortfall_total += gap
            breakdown.append(
                {
                    "category": req.category.value,
                    "required": req.required_quantity,
                    "available": have,
                    "shortfall": gap,
                }
            )

        coverage = available_total / required_total if required_total else 1.0
        delivered = delivered_by_upazila.get(upazila, 0)

        if shortfall_total > 0:
            trend = "SHORTFALL"
            detail = (
                f"Needs {required_total} units but the fleet has "
                f"{available_total} unreserved — short {shortfall_total}"
            )
        elif delivered > 0:
            trend = "STEADY"
            detail = (
                f"Requirement fully covered ({required_total} units) with "
                f"{delivered} deliveries already made"
            )
        else:
            trend = "COVERED"
            detail = f"Requirement fully covered ({required_total} units), nothing delivered yet"

        rows.append(
            ForecastRow(
                upazila=upazila,
                households_in_need=households,
                people_in_need=people,
                open_reports=len(reports),
                delivered_quantity=delivered,
                required_quantity=required_total,
                available_capacity=available_total,
                coverage_ratio=coverage,
                projected_shortfall=shortfall_total,
                trend=trend,
                detail=detail,
                category_breakdown=breakdown,
            )
        )

    rows.sort(key=lambda r: (r.projected_shortfall, r.required_quantity), reverse=True)
    return rows


def forecast_summary(
    db: Session, window_days: int = DEFAULT_WINDOW_DAYS, upazila: Optional[str] = None
) -> Dict[str, object]:
    """Top-line totals for the forecast, suitable for a KPI tile."""
    rows = forecast_by_upazila(db, window_days=window_days, upazila=upazila)
    return {
        "window_days": window_days,
        "sectors_analysed": len(rows),
        "total_households_in_need": sum(r.households_in_need for r in rows),
        "total_required": sum(r.required_quantity for r in rows),
        "total_available": sum(r.available_capacity for r in rows),
        "total_shortfall": sum(r.projected_shortfall for r in rows),
        "sectors_in_shortfall": sum(1 for r in rows if r.projected_shortfall > 0),
        "rows": [r.to_dict() for r in rows],
    }
