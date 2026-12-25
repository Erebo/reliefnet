"""
ReliefNet — Product Intelligence API.

Exposes the four decision-support capabilities behind a single surface so
the dashboard can render them together:

  * `/intelligence/triage`        — auto-triage & location-aware priority
  * `/intelligence/recommendations` — resource & provider recommendation
  * `/intelligence/duplicates`    — cross-report duplicate detection
  * `/intelligence/forecast`      — demand vs capacity forecasting
  * `/intelligence/analyze/{id}`  — re-run the SMS parser on a stored report
  * `/intelligence/dashboard`     — all of the above, for one request

Seeded samples and SMS simulator output are included and carry `is_demo_data`.
Dispatch plans never put real stock against a sample report, or the reverse.
"""

from datetime import datetime, timezone
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.security import get_current_user
from backend.app.models.enums import UserRole
from backend.app.models.provider import ReliefProvider
from backend.app.models.report import CommunityReport
from backend.app.models.user import User
from backend.app.nlp.inference import get_engine, parse_sms_report
from backend.app.services import llm_service
from backend.app.services.duplicate_service import cluster_duplicates, find_duplicates
from backend.app.services.evidence_service import (
    compare,
    reading_from_rules,
    unconfirmed_details,
)
from backend.app.services.forecast_service import forecast_summary
from backend.app.services.gap_service import detect_operational_gaps
from backend.app.services.metrics_service import operational_metrics
from backend.app.services.recommendation_service import (
    coverage_summary,
    plan_dispatch,
    recommend_providers,
    sector_requirements,
)
from backend.app.services.triage_service import (
    triage_pending_reports,
)
from backend.app.services.urgency_service import urgency

router = APIRouter()


@lru_cache(maxsize=2048)
def _local_parse(message: str, model_ready: bool) -> dict:
    """The local parser, remembered per message. `model_ready` keeps answers from before it loaded apart."""
    return parse_sms_report(sender="", raw_message=message)


def _analysis(db: Session, report: CommunityReport, reading: Optional[dict]) -> dict:
    """What the message says: the LLM's reading if there is one, else the local parser's."""
    parsed = _local_parse(report.raw_message, settings.NLP_MODEL_ENABLED and get_engine().available)
    if reading:
        return {"parser": "LLM", **llm_service.as_analysis(db, reading, parsed)}
    return {
        "parser": parsed["parser"],
        "missing_fields": parsed["missing_fields"],
        "extracted": {
            "division": parsed.get("division"),
            "district": parsed.get("district"),
            "upazila": parsed.get("upazila"),
            "latitude": parsed.get("lat"),
            "longitude": parsed.get("lon"),
            "location_confidence": parsed.get("location_confidence"),
            "need_type": parsed.get("need_type_string"),
            "severity": parsed.get("severity"),
            "people_affected": parsed.get("people_affected"),
            "households_affected": parsed.get("households_affected"),
            "is_trapped": bool(parsed.get("is_trapped")),
        },
    }


def _rank(db: Session, upazila: Optional[str] = None) -> Tuple[List[dict], dict, Dict[str, int]]:
    """
    Open reports, most urgent first; what ranked them; and unconfirmed households per area.

    Saved details that neither the message nor staff back up are listed on the
    item instead of raising its score.
    """
    reports = {
        r.id: r for r in db.query(CommunityReport).filter(
            CommunityReport.id.in_([t.report_id for t in triage_pending_reports(db, limit=None, upazila=upazila)])
        )
    }
    scores, ai = urgency(db, reports.values())
    ranked, issues, unconfirmed_households = [], {}, {}
    for report in reports.values():
        reading = ai["readings"].get(report.id) or reading_from_rules(report.raw_message)
        score = scores[report.id]
        details = unconfirmed_details(report, reading)
        analysis = _analysis(db, report, ai["readings"].get(report.id))
        issues[report.id] = list(compare(report, analysis)["issues"].values())
        ranked.append((score, details))
        if "people" in details and report.upazila:
            area = report.upazila.strip().lower()
            unconfirmed_households[area] = unconfirmed_households.get(area, 0) + (report.households_affected or 0)
    ranked.sort(key=lambda pair: (-pair[0].score, -pair[0].report_id))
    items = [
        {**score.to_dict(), "unconfirmed": list(details.values()), "issues": issues[score.report_id]}
        for score, details in ranked
    ]
    status = {"status": ai["status"], "model": ai["model"], "ranked": len(ai["answers"])}
    return items, status, unconfirmed_households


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
    items, ai, _ = _rank(db)
    return {"queue_length": len(items), "ai": ai, "items": items[:limit]}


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
    sample_ids = {
        pid for (pid,) in db.query(ReliefProvider.id).filter(ReliefProvider.is_demo_data.is_(True))
    }
    provider_dicts = [
        {**p.to_dict(), "is_demo_data": p.provider_id in sample_ids, "plan": plan_dispatch(db, upazila, p.provider_id)} for p in providers
    ]
    if current_user.role == UserRole.VIEWER:
        for p in provider_dicts:
            p["phone"] = ""
    return {
        "upazila": upazila,
        "requirements": [r.to_dict() for r in requirements],
        "providers": provider_dicts,
        "coverage": coverage,
    }


@router.get("/analyze/{report_id}")
def analyze_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Re-run the SMS parser on a report's original message.

    The report is not changed.  `parser` says what read it: the LLM, the local
    model, or only keyword rules.  `issues` lists what still differs from the saved
    record.  `ai_status` is "working" while the LLM's
    answer is on its way.  `missing_fields` lists what the message does not state.
    """
    report = db.query(CommunityReport).filter(CommunityReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    ai = llm_service.lookup(db, [report], "read")
    analysis = _analysis(db, report, ai["readings"].get(report.id))
    return {
        "report_id": report.id,
        "ai_status": ai["status"],
        "model": ai["model"],
        **analysis,
        **compare(report, analysis),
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
    triage, ai, unconfirmed_households = _rank(db, upazila)

    duplicates = find_duplicates(db, upazila=upazila)
    clusters = cluster_duplicates(db, upazila=upazila)
    forecast = forecast_summary(db, upazila=upazila)
    for row in forecast["rows"]:
        row["unconfirmed_households"] = unconfirmed_households.get(row["upazila"].strip().lower(), 0)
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

    to_review = [{"report_id": t["report_id"], "issues": t["issues"]} for t in triage if t["issues"]]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "upazila": upazila,
        "metrics": operational_metrics(db, forecast["rows"], upazila),
        "provider_count": db.query(ReliefProvider).count(),
        "triage": {
            "queue_length": len(triage),
            "ai": ai,
            "items": triage[:limit],
        },
        "review": {"count": len(to_review), "items": to_review[:limit]},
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
