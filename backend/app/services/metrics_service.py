"""
ReliefNet: operational numbers for the Intelligence dashboard.

Counts and times read straight from saved reports, assignments and deliveries.
A figure that cannot be worked out is None, never a stand-in.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app.models.assignment import ReliefAssignment
from backend.app.models.delivery import ReliefDelivery
from backend.app.models.enums import AssignmentStatus, ReportStatus, SeverityLevel
from backend.app.models.provider import ReliefProvider
from backend.app.models.report import CommunityReport
from backend.app.services.forecast_service import _sector_capacity
from backend.app.services.recommendation_service import _operating_upazilas, has_headcount

UNVERIFIED = {ReportStatus.UNVERIFIED, ReportStatus.PENDING_VERIFICATION}
WAITING = UNVERIFIED | {ReportStatus.VERIFIED, ReportStatus.PARTIALLY_VERIFIED}
URGENT = {SeverityLevel.CRITICAL, SeverityLevel.SEVERE}
UNDER_WAY = {
    AssignmentStatus.ASSIGNED, AssignmentStatus.ACCEPTED, AssignmentStatus.PREPARING,
    AssignmentStatus.DISPATCHED, AssignmentStatus.IN_TRANSIT,
}
BANGLADESH = timezone(timedelta(hours=6))
DAYS_SHOWN = 14
HOURS_SHOWN = 48
HOURS_PER_BAR = 3


def _utc(value: datetime) -> datetime:
    """SQLite gives times back without a zone; they are saved as UTC."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _median_minutes(gaps: List[timedelta]) -> Optional[int]:
    minutes = [g.total_seconds() / 60 for g in gaps if g.total_seconds() >= 0]
    return round(median(minutes)) if minutes else None


def _received(reports: List[CommunityReport], now: datetime) -> Dict[str, object]:
    """
    Reports per day for two weeks, in Bangladesh days. When everything in that
    time came in the last two days, per three hours instead.
    """
    times = [_utc(r.created_at).astimezone(BANGLADESH) for r in reports]
    local = now.astimezone(BANGLADESH)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    first_day = midnight - timedelta(days=DAYS_SHOWN - 1)
    recent = [t for t in times if t >= first_day]
    if recent and min(recent) >= local - timedelta(hours=HOURS_SHOWN - HOURS_PER_BAR):
        step, bars = timedelta(hours=HOURS_PER_BAR), HOURS_SHOWN // HOURS_PER_BAR
        last = midnight + timedelta(hours=local.hour // HOURS_PER_BAR * HOURS_PER_BAR)
        start = last - step * (bars - 1)
    else:
        step, bars, start = timedelta(days=1), DAYS_SHOWN, first_day
    counts = [0] * bars
    for t in times:
        at = (t - start) // step
        if 0 <= at < bars:
            counts[at] += 1
    return {
        "bucket_hours": int(step.total_seconds() // 3600),
        "buckets": [{"start": (start + step * i).isoformat(), "count": n} for i, n in enumerate(counts)],
    }


def operational_metrics(
    db: Session, forecast_rows: List[dict], upazila: Optional[str] = None, now: Optional[datetime] = None,
) -> Dict[str, object]:
    """Everything the dashboard draws, for one area or all. `forecast_rows` are for the same area."""
    now = now or datetime.now(timezone.utc)
    area = (upazila or "").strip().lower()

    def here(name: Optional[str]) -> bool:
        return not area or (name or "").strip().lower() == area

    reports = [r for r in db.query(CommunityReport).all() if here(r.upazila)]
    assignments = {a.id: a for a in db.query(ReliefAssignment).all() if here(a.destination_upazila)}
    deliveries = [d for d in db.query(ReliefDelivery).all() if d.assignment_id in assignments]

    # The same reports as the "What needs action first" list.
    waiting = [r for r in reports if r.status in WAITING and r.assignment_id is None]
    oldest = min(waiting, key=lambda r: _utc(r.created_at), default=None)
    being_served = [
        r for r in reports
        if r.status == ReportStatus.IN_PROGRESS or (r.status in WAITING and r.assignment_id is not None)
    ]

    assigned_after, delivered_after = [], []
    for r in reports:
        a = assignments.get(r.assignment_id)
        if a and a.status != AssignmentStatus.CANCELLED:
            assigned_after.append(_utc(a.created_at) - _utc(r.created_at))
    for a in assignments.values():
        if a.delivered_at and a.status != AssignmentStatus.CANCELLED:
            delivered_after.append(_utc(a.delivered_at) - _utc(a.created_at))

    # Stock is counted once, however many of these areas its provider works in.
    names = {row["upazila"].strip().lower() for row in forecast_rows}
    providers = db.query(ReliefProvider).filter(
        ReliefProvider.is_available.is_(True), ReliefProvider.is_verified.is_(True)
    ).all()
    free: Dict[str, int] = {}
    for p in providers:
        reach = names & _operating_upazilas(p)
        if reach:
            for category, qty in _sector_capacity([p], next(iter(reach))).items():
                free[category.value] = free.get(category.value, 0) + qty
    required: Dict[str, int] = {}
    for row in forecast_rows:
        for c in row["category_breakdown"]:
            required[c["category"]] = required.get(c["category"], 0) + c["required"]

    short = {row["upazila"].strip().lower() for row in forecast_rows if row["projected_shortfall"] > 0}
    areas: Dict[str, dict] = {}
    for r in waiting:
        if not (r.upazila or "").strip():
            continue
        entry = areas.setdefault(r.upazila.strip().lower(), {
            "upazila": r.upazila, "waiting": 0, "urgent": 0, "people": 0, "oldest_minutes": 0,
            "short_of_stock": r.upazila.strip().lower() in short,
        })
        entry["waiting"] += 1
        entry["urgent"] += r.severity in URGENT
        entry["people"] += r.people_affected or 0
        entry["oldest_minutes"] = max(entry["oldest_minutes"], int((now - _utc(r.created_at)).total_seconds() // 60))

    return {
        "waiting": len(waiting),
        "urgent": sum(r.severity in URGENT for r in waiting),
        "people_waiting": sum(r.people_affected or 0 for r in waiting),
        "without_headcount": sum(not has_headcount(r) for r in waiting),
        "to_verify": sum(r.status in UNVERIFIED for r in waiting),
        "without_location": sum(not (r.upazila or "").strip() for r in waiting),
        "oldest": oldest and {
            "report_id": oldest.id,
            "minutes": max(0, int((now - _utc(oldest.created_at)).total_seconds() // 60)),
        },
        "areas_short": len(short),
        "areas_planned": len(forecast_rows),
        "under_way": sum(a.status in UNDER_WAY for a in assignments.values()),
        "deliveries": len(deliveries),
        "people_reached": sum(d.people_served or 0 for d in deliveries),
        "minutes_to_assign": _median_minutes(assigned_after),
        "minutes_to_deliver": _median_minutes(delivered_after),
        "severity": {s.value: sum(r.severity == s for r in waiting) for s in SeverityLevel},
        "progress": {
            "to_verify": sum(r.status in UNVERIFIED for r in waiting),
            "verified": sum(r.status not in UNVERIFIED for r in waiting),
            "being_served": len(being_served),
            "resolved": sum(r.status == ReportStatus.RESOLVED for r in reports),
            "rejected": sum(r.status == ReportStatus.REJECTED for r in reports),
        },
        "received": _received(reports, now),
        "stock": sorted(
            ({"category": c, "required": n, "free": free.get(c, 0)} for c, n in required.items() if n > 0),
            key=lambda s: s["free"] / s["required"],
        ),
        "areas": sorted(areas.values(), key=lambda a: (-a["urgent"], -a["waiting"], a["upazila"])),
    }
