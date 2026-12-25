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

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app.models.assignment import ReliefAssignment
from backend.app.models.enums import AssignmentStatus, ReportStatus, ResourceCategory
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
    outstanding_quantity: int = 0
    reports_without_headcount: int = 0
    category_breakdown: List[Dict[str, object]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "upazila": self.upazila,
            "households_in_need": self.households_in_need,
            "people_in_need": self.people_in_need,
            "open_reports": self.open_reports,
            "delivered_quantity": self.delivered_quantity,
            "required_quantity": self.required_quantity,
            "outstanding_quantity": self.outstanding_quantity,
            "available_capacity": self.available_capacity,
            "coverage_ratio": round(self.coverage_ratio, 3),
            "projected_shortfall": self.projected_shortfall,
            "trend": self.trend,
            "detail": self.detail,
            "reports_without_headcount": self.reports_without_headcount,
            "category_breakdown": self.category_breakdown,
        }


def _sector_capacity(providers: List[ReliefProvider], upazila: str) -> Dict[ResourceCategory, int]:
    """Unreserved stock held by verified, available providers operating in `upazila`."""
    from backend.app.services.recommendation_service import _operating_upazilas

    target_lower = upazila.strip().lower()
    capacity: Dict[ResourceCategory, int] = {}
    for provider in providers:
        if target_lower not in _operating_upazilas(provider):
            continue
        for resource in provider.resources:
            free = resource.available_qty
            if free > 0:
                capacity[resource.category] = capacity.get(resource.category, 0) + free
    return capacity


def _delivered_units_for_assignment(assignment: ReliefAssignment) -> int:
    """Sum actual delivered item quantities from deliveries, or allocated_resources fallback."""
    if assignment.deliveries:
        total = 0
        for delivery in assignment.deliveries:
            for item in delivery.items:
                total += max(0, int(item.quantity_delivered or 0))
        if total > 0:
            return total

    if assignment.allocated_resources:
        try:
            items = json.loads(assignment.allocated_resources)
            if isinstance(items, list):
                return sum(max(0, int(itm.get("quantity", 0) or 0)) for itm in items if isinstance(itm, dict))
        except (TypeError, ValueError):
            pass
    return 0


def forecast_by_upazila(
    db: Session, window_days: int = DEFAULT_WINDOW_DAYS, upazila: Optional[str] = None,
) -> List[ForecastRow]:
    """
    Build a demand-vs-capacity forecast for every sector with open need.

    Only unreserved stock from verified providers that actually operate in each
    upazila counts toward that sector's available capacity.
    """
    from backend.app.services.recommendation_service import (
        has_headcount,
        sector_requirements,
    )

    providers = (
        db.query(ReliefProvider)
        .filter(
            ReliefProvider.is_available.is_(True),
            ReliefProvider.is_verified.is_(True),
        )
        .all()
    )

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
        if not report.upazila:
            continue  # cannot be planned for until someone locates it
        by_upazila.setdefault(report.upazila, []).append(report)

    # Delivered volume (in units) per sector from completed assignments / deliveries.
    delivered_by_upazila: Dict[str, int] = {}
    assignments = (
        db.query(ReliefAssignment)
        .filter(
            (ReliefAssignment.delivered_at.isnot(None))
            | (ReliefAssignment.status == AssignmentStatus.DELIVERED)
        )
        .all()
    )
    for assignment in assignments:
        key = (assignment.destination_upazila or "").strip().lower()
        if not key:
            continue
        delivered_by_upazila[key] = delivered_by_upazila.get(key, 0) + _delivered_units_for_assignment(assignment)

    rows: List[ForecastRow] = []

    for sector_name, reports in by_upazila.items():
        households = sum(r.households_affected or 0 for r in reports)
        people = sum(r.people_affected or 0 for r in reports)

        requirements = sector_requirements(db, sector_name)
        required_total = sum(r.required_quantity for r in requirements)
        capacity = _sector_capacity(providers, sector_name)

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
        delivered = delivered_by_upazila.get(sector_name.strip().lower(), 0)

        if shortfall_total > 0:
            trend = "SHORTFALL"
            detail = (
                f"Needs {required_total} units; local operating fleet has "
                f"{available_total} unreserved — short {shortfall_total}"
            )
        elif delivered > 0:
            trend = "STEADY"
            detail = (
                f"Requirement covered ({required_total} units) with "
                f"{delivered} units delivered"
            )
        else:
            trend = "COVERED"
            detail = f"Local operating fleet covers {required_total} units; 0 delivered yet"

        rows.append(
            ForecastRow(
                upazila=sector_name,
                households_in_need=households,
                people_in_need=people,
                open_reports=len(reports),
                delivered_quantity=delivered,
                required_quantity=required_total,
                outstanding_quantity=required_total,
                available_capacity=available_total,
                coverage_ratio=coverage,
                projected_shortfall=shortfall_total,
                trend=trend,
                detail=detail,
                category_breakdown=breakdown,
                reports_without_headcount=sum(1 for r in reports if not has_headcount(r)),
            )
        )

    rows.sort(key=lambda r: (r.projected_shortfall, r.required_quantity), reverse=True)
    return rows


def forecast_summary(
    db: Session, window_days: int = DEFAULT_WINDOW_DAYS, upazila: Optional[str] = None,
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
