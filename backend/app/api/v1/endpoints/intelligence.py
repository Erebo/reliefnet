"""
ReliefNet — Product Intelligence API.

Exposes the four decision-support capabilities behind a single surface so
the dashboard can render them together:

  * `/intelligence/triage`        — auto-triage & location-aware priority
  * `/intelligence/recommendations` — resource & provider recommendation
  * `/intelligence/duplicates`    — cross-report duplicate detection
  * `/intelligence/forecast`      — demand vs capacity forecasting
  * `/intelligence/dashboard`     — all of the above, for one request
"""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.security import get_current_user
from backend.app.models.enums import UserRole
from backend.app.models.user import User
from backend.app.services.duplicate_service import cluster_duplicates, find_duplicates
from backend.app.services.forecast_service import forecast_summary
from backend.app.services.gap_service import detect_operational_gaps
from backend.app.services.recommendation_service import (
    coverage_summary,
    recommend_providers,
    sector_requirements,
)
from backend.app.services.triage_service import (
    triage_pending_reports,
)

router = APIRouter()


@router.get("/triage")
def get_triage_queue(
    db: Session = Depends(get_db),
    limit: int = Query(25, ge=1, le=200),
    current_user: User = Depends(get_current_user),
):
    """
    Ranked auto-triage queue.

    Every open report is scored on severity, trapped population, people
    affected, life-safety needs, and location confidence.  The contributing
    signals are returned with each score so the ranking can be explained.
    """
    scores = triage_pending_reports(db, limit=limit)
    scores.sort(key=lambda s: s.score, reverse=True)
    return {
        "queue_length": len(scores),
        "items": [s.to_dict() for s in scores],
    }


@router.get("/recommendations")
def get_resource_recommendations(
    db: Session = Depends(get_db),
    upazila: str = Query(..., description="Target upazila to plan for"),
    limit: int = Query(5, ge=1, le=50),
    current_user: User = Depends(get_current_user),
):
    """
    Recommend which providers should serve a sector, and what is still short.

    Recommendations respect the double-entry ledger: only unreserved stock
    is offered, and providers are ranked below those who operate in the
    target upazila.
    """
    requirements = sector_requirements(db, upazila)
    providers = recommend_providers(db, upazila, limit=limit)
    coverage = coverage_summary(db, upazila)
    provider_dicts = [p.to_dict() for p in providers]
    if current_user.role == UserRole.VIEWER:
        for p in provider_dicts:
            p["phone"] = ""
    return {
        "upazila": upazila,
        "requirements": [r.to_dict() for r in requirements],
        "providers": provider_dicts,
        "coverage": coverage,
    }


@router.get("/duplicates")
def get_duplicate_reports(
    db: Session = Depends(get_db),
    upazila: Optional[str] = Query(None, description="Restrict to one upazila"),
    threshold: float = Query(0.72, ge=0.0, le=1.0),
    current_user: User = Depends(get_current_user),
):
    """
    Find reports that appear to describe the same incident.

    Combines spatial proximity, text overlap, and arrival time into one
    similarity score.  Returns both the individual pairs and the incident
    clusters they form.
    """
    pairs = find_duplicates(db, upazila=upazila, threshold=threshold)
    clusters = cluster_duplicates(db, upazila=upazila, threshold=threshold)
    return {
        "threshold": threshold,
        "duplicate_pair_count": len(pairs),
        "cluster_count": len(clusters),
        "pairs": [p.to_dict() for p in pairs],
        "clusters": [c.to_dict() for c in clusters],
    }


@router.get("/forecast")
def get_demand_capacity_forecast(
    db: Session = Depends(get_db),
    window_days: int = Query(30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
):
    """
    Transparent demand-vs-capacity forecast per sector.

    Demand comes from open community reports; capacity comes from
    unreserved stock across verified, available providers.
    """
    return forecast_summary(db, window_days=window_days)


@router.get("/dashboard")
def get_intelligence_dashboard(
    db: Session = Depends(get_db),
    upazila: Optional[str] = Query(None),
    limit: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
):
    """
    The whole intelligence surface in one payload.

    Backs the Operations & Command dashboard so it renders from a single
    request rather than five.
    """
    triage = triage_pending_reports(db, limit=limit, upazila=upazila)
    triage.sort(key=lambda s: s.score, reverse=True)

    duplicates = find_duplicates(db, upazila=upazila)
    clusters = cluster_duplicates(db, upazila=upazila)
    forecast = forecast_summary(db, upazila=upazila)
    gaps = detect_operational_gaps(db)
    if upazila and upazila.strip():
        target = upazila.strip().lower()
        gaps = [g for g in gaps if (g.upazila or "").strip().lower() == target]

    recommendations = []
    coverage = None
    if upazila:
        requirements = sector_requirements(db, upazila)
        providers = recommend_providers(db, upazila, limit=5)
        coverage = coverage_summary(db, upazila)
        provider_dicts = [p.to_dict() for p in providers]
        if current_user.role == UserRole.VIEWER:
            for p in provider_dicts:
                p["phone"] = ""
        recommendations = [
            {
                "upazila": upazila,
                "requirements": [r.to_dict() for r in requirements],
                "providers": provider_dicts,
            }
        ]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "upazila": upazila,
        "triage": {
            "queue_length": len(triage),
            "items": [s.to_dict() for s in triage],
        },
        "duplicates": {
            "duplicate_pair_count": len(duplicates),
            "cluster_count": len(clusters),
            "pairs": [p.to_dict() for p in duplicates[:limit]],
            "clusters": [c.to_dict() for c in clusters],
        },
        "forecast": forecast,
        "recommendations": recommendations,
        "coverage": coverage,
        "gaps": [g.model_dump() for g in gaps[:limit]],
        "gap_count": len(gaps),
    }
