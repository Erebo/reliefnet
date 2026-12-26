"""
ReliefNet — Auto-Triage Scoring.

Turns the raw signals on a community report into a single dispatch priority
score, so an operator does not have to judge each incoming SMS by hand.

The score is deliberately transparent: every contributing signal is returned
alongside the total, with the points it contributed, so the ranking can be
explained rather than trusted blindly.  That matters for a relief platform —
an operator has to be able to see *why* something was escalated.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app.models.enums import (
    AssignmentPriority,
    ReportStatus,
    SeverityLevel,
)
from backend.app.models.report import CommunityReport


# Weights are normalised so a perfect report scores 100.
WEIGHT_SEVERITY = 30.0
WEIGHT_TRAPPED = 25.0
WEIGHT_PEOPLE = 20.0
WEIGHT_NEEDS = 15.0
WEIGHT_CONFIDENCE = 10.0

# Need categories that imply a life-safety dependency rather than a
# material shortfall.  A family without a boat cannot be reached; a family
# without a second bag of rice can wait.
URGENT_NEEDS = {"boat rescue", "rescue boat", "boat evacuation", "boat", "medicine", "medical", "shelter"}

# People affected at which the population term saturates.
PEOPLE_SATURATION = 200.0

SEVERITY_POINTS = {
    SeverityLevel.CRITICAL: 1.0,
    SeverityLevel.SEVERE: 0.75,
    SeverityLevel.HIGH: 0.6,
    SeverityLevel.MODERATE: 0.35,
    SeverityLevel.LOW: 0.1,
}

CONFIDENCE_POINTS = {"HIGH": 1.0, "MEDIUM": 0.6, "LOW": 0.3}

# Reports that are already being handled must not keep climbing the queue.
STATUS_MULTIPLIER = {
    ReportStatus.RESOLVED: 0.0,
    ReportStatus.REJECTED: 0.0,
    ReportStatus.IN_PROGRESS: 0.2,
    ReportStatus.PARTIALLY_VERIFIED: 0.5,
    ReportStatus.VERIFIED: 0.8,
    ReportStatus.PENDING_VERIFICATION: 1.0,
    ReportStatus.UNVERIFIED: 1.0,
}


@dataclass
class TriageSignal:
    """One contributing factor in a triage score."""

    label: str
    points: float
    detail: str

    def to_dict(self) -> Dict[str, object]:
        return {"label": self.label, "points": round(self.points, 1), "detail": self.detail}


@dataclass
class TriageScore:
    """The triage assessment for a single report."""

    report_id: int
    score: float
    priority: AssignmentPriority
    rationale: str
    signals: List[TriageSignal] = field(default_factory=list)
    source: str = "RULES"

    def apply_llm(self, urgency: int, reason: str) -> None:
        self.score = float(urgency)
        self.priority = _priority_for_score(self.score)
        self.rationale = reason
        self.signals = []
        self.source = "LLM"

    def to_dict(self) -> Dict[str, object]:
        return {
            "report_id": self.report_id,
            "score": round(self.score, 1),
            "priority": self.priority.value,
            "rationale": self.rationale,
            "signals": [s.to_dict() for s in self.signals],
            "source": self.source,
        }


def _parse_needs(need_type: Optional[str]) -> List[str]:
    if not need_type:
        return []
    return [n.strip() for n in need_type.split(",") if n.strip()]


def _priority_for_score(score: float) -> AssignmentPriority:
    if score >= 70:
        return AssignmentPriority.CRITICAL
    if score >= 45:
        return AssignmentPriority.HIGH
    if score >= 25:
        return AssignmentPriority.MEDIUM
    return AssignmentPriority.LOW


def score_report(report: CommunityReport) -> TriageScore:
    """
    Score one report.

    The signals are deliberately independent of each other so a single very
    strong signal (a trapped family) can still escalate a report that is
    otherwise small, and so an operator can see exactly which signal drove
    the decision.
    """
    signals: List[TriageSignal] = []

    # 1. Severity
    severity_factor = SEVERITY_POINTS.get(report.severity, 0.3)
    severity_points = WEIGHT_SEVERITY * severity_factor
    signals.append(
        TriageSignal(
            "Severity",
            severity_points,
            f"{report.severity.value} severity",
        )
    )

    # 2. Trapped
    if report.is_trapped:
        signals.append(
            TriageSignal(
                "Trapped",
                WEIGHT_TRAPPED,
                "Reporter reports people cut off or stranded",
            )
        )
    else:
        signals.append(TriageSignal("Trapped", 0.0, "No trapped population reported"))

    # 3. Population affected
    households = getattr(report, "households_affected", None)
    people = report.people_affected or (households * 4 if households else 0)
    people_factor = min(1.0, math.log1p(people) / math.log1p(PEOPLE_SATURATION))
    people_points = WEIGHT_PEOPLE * people_factor
    signals.append(
        TriageSignal(
            "People affected",
            people_points,
            f"{report.people_affected} people reported affected"
            if report.people_affected
            else f"{households} households reported affected"
            if households
            else "Number of people not stated",
        )
    )

    # 4. Life-safety needs
    needs = _parse_needs(report.need_type)
    urgent_hits = [n for n in needs if n.lower() in URGENT_NEEDS]
    if urgent_hits:
        need_factor = min(1.0, len(urgent_hits) / 2.0)
        need_points = WEIGHT_NEEDS * need_factor
        detail = f"Life-safety need: {', '.join(urgent_hits)}"
    elif needs:
        need_points = WEIGHT_NEEDS * 0.3
        detail = f"Material need: {', '.join(needs)}"
    else:
        need_points = 0.0
        detail = "No specific need stated"
    signals.append(TriageSignal("Needs", need_points, detail))

    # 5. Location confidence
    confidence = (report.location_confidence or "MEDIUM").upper()
    confidence_points = WEIGHT_CONFIDENCE * CONFIDENCE_POINTS.get(confidence, 0.6)
    if not (report.upazila or report.district):
        confidence_points = 0.0
    signals.append(
        TriageSignal(
            "Location confidence",
            confidence_points,
            f"{confidence.title()} confidence in the reported location"
            if report.upazila or report.district else "Location not stated",
        )
    )

    raw_total = sum(s.points for s in signals)

    # Handled reports should not compete for fresh dispatches.
    multiplier = STATUS_MULTIPLIER.get(report.status, 1.0)
    total = raw_total * multiplier

    if multiplier < 1.0:
        signals.append(
            TriageSignal(
                "Workflow status",
                0.0,
                f"Report is {report.status.value}; priority damped to {multiplier:.0%}",
            )
        )

    priority = _priority_for_score(total)

    top = sorted(signals, key=lambda s: s.points, reverse=True)[:2]
    driver = top[0].detail if top else "No contributing signals"
    rationale = (
        f"{priority.value} priority ({total:.0f}/100) — driven by {driver}"
        if top and top[0].points > 0
        else f"{priority.value} priority ({total:.0f}/100)"
    )

    return TriageScore(
        report_id=report.id,
        score=total,
        priority=priority,
        rationale=rationale,
        signals=signals,
    )


def triage_pending_reports(
    db: Session, limit: Optional[int] = 50, upazila: Optional[str] = None,
) -> List[TriageScore]:
    """
    Score the reports still awaiting a dispatch decision, most urgent first.

    Every open report is scored before `limit` applies, so an old critical
    report is never pushed out by newer, less urgent ones.

    Reports already assigned or resolved are excluded: they are out of the
    queue, not low priority.
    """
    query = (
        db.query(CommunityReport)
        .filter(
            CommunityReport.status.in_(
                [
                    ReportStatus.UNVERIFIED,
                    ReportStatus.PENDING_VERIFICATION,
                    ReportStatus.VERIFIED,
                    ReportStatus.PARTIALLY_VERIFIED,
                ]
            ),
            CommunityReport.assignment_id.is_(None),
        )
    )
    if upazila and upazila.strip():
        query = query.filter(CommunityReport.upazila.ilike(upazila.strip()))
    reports = query.order_by(CommunityReport.created_at.desc()).all()
    scores = sorted((score_report(r) for r in reports), key=lambda s: s.score, reverse=True)
    return scores[:limit]
