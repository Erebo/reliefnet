"""
ReliefNet — How urgent each report is, and so each dispatch.

The panel's ranking, dispatch plans and assignment priority all come from here,
so they cannot disagree. The LLM's score is used where it has answered and the
formula elsewhere. Both see only the message and details staff confirmed.
"""

from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.app.models.enums import AssignmentPriority, ReportStatus
from backend.app.models.report import CommunityReport
from backend.app.services import llm_service
from backend.app.services.evidence_service import backed_view, reading_from_rules
from backend.app.services.triage_service import TriageScore, score_report

OPEN_STATUSES = [
    ReportStatus.UNVERIFIED, ReportStatus.PENDING_VERIFICATION,
    ReportStatus.VERIFIED, ReportStatus.PARTIALLY_VERIFIED,
]

# How many waiting reports a dispatch takes on when none are named.
MAX_AUTO_LINKED = 5


def urgency(db: Session, reports: Iterable[CommunityReport]) -> Tuple[Dict[int, TriageScore], Dict[str, Any]]:
    """Score per report id, and the LLM lookup behind it (status, model, readings)."""
    reports = list(reports)
    ai = llm_service.lookup(db, reports, "rank")
    scores = {}
    for report in reports:
        reading = ai["readings"].get(report.id) or reading_from_rules(report.raw_message)
        score = score_report(backed_view(report, reading))
        answer = ai["answers"].get(report.id)
        if answer:
            score.apply_llm(answer["urgency"], answer["reason"])
        scores[report.id] = score
    return scores, ai


def reports_to_serve(
    db: Session, upazila: str, report_ids: Optional[List[int]], sample: bool
) -> Tuple[List[int], AssignmentPriority]:
    """
    The reports a new dispatch takes on, and its priority: that of the most urgent one.

    Named reports are taken as given. Otherwise it is the area's most urgent
    waiting reports, never mixing sample and real ones. MEDIUM when there are none.
    """
    query = db.query(CommunityReport)
    if report_ids:
        query = query.filter(CommunityReport.id.in_(report_ids))
    else:
        query = query.filter(
            CommunityReport.is_demo_data.is_(sample),
            CommunityReport.upazila.ilike(upazila.strip()),
            CommunityReport.assignment_id.is_(None),
            CommunityReport.status.in_(OPEN_STATUSES),
        )
    scores, _ = urgency(db, query.all())
    ranked = sorted(scores.values(), key=lambda s: s.score, reverse=True)
    if not ranked:
        return [], AssignmentPriority.MEDIUM
    if not report_ids:
        ranked = ranked[:MAX_AUTO_LINKED]
    return [s.report_id for s in ranked], ranked[0].priority
