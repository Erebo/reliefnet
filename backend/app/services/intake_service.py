"""
ReliefNet — Report intake.

One path from a citizen's message to a stored report, whatever channel it came
through. Only what the message states is stored; anything else stays empty for
a person to fill in.
"""

from typing import Any, Dict, Optional, Tuple

from sqlalchemy.orm import Session

from backend.app.models.enums import ReportSource, ReportStatus, SeverityLevel
from backend.app.models.report import CommunityReport
from backend.app.nlp.inference import parse_sms_report


def add_report_from_message(
    db: Session,
    body: str,
    sender: Optional[str],
    source: ReportSource,
    is_demo_data: bool = False,
    notes: Optional[str] = None,
) -> Tuple[CommunityReport, Dict[str, Any]]:
    """Parse a message and add the report to the session. The caller commits."""
    parsed = parse_sms_report(sender=sender or "", raw_message=body)
    report = CommunityReport(
        source=source,
        sender_phone=sender,
        reporter_name=f"{source.value.title()} contact ({sender[-4:]})" if sender else None,
        raw_message=body,
        division=parsed.get("division"),
        district=parsed.get("district"),
        upazila=parsed.get("upazila"),
        union=parsed.get("union"),
        latitude=parsed.get("lat"),
        longitude=parsed.get("lon"),
        location_confidence=parsed.get("location_confidence") or "LOW",
        need_type=parsed.get("need_type_string") or None,
        severity=SeverityLevel(parsed["severity"]),
        people_affected=parsed.get("people_affected"),
        households_affected=parsed.get("households_affected"),
        is_trapped=bool(parsed.get("is_trapped")),
        status=ReportStatus.UNVERIFIED,
        is_demo_data=is_demo_data,
        notes=notes,
    )
    db.add(report)
    db.flush()
    return report, parsed
