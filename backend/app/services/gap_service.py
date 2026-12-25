import json
from datetime import datetime, timezone
from typing import Dict, List, Tuple
from sqlalchemy.orm import Session

from backend.app.models.report import CommunityReport
from backend.app.models.assignment import ReliefAssignment
from backend.app.models.verification import VerificationRecord
from backend.app.models.enums import GapType, SeverityLevel, ReportStatus, AssignmentStatus, VerificationStatus
from backend.app.schemas.gap import GapAlertOut


OPEN_STATUSES = [
    ReportStatus.UNVERIFIED, ReportStatus.PENDING_VERIFICATION,
    ReportStatus.VERIFIED, ReportStatus.PARTIALLY_VERIFIED,
]
ACTIVE_ASSIGNMENT_STATUSES = [
    AssignmentStatus.ASSIGNED, AssignmentStatus.ACCEPTED, AssignmentStatus.PREPARING,
    AssignmentStatus.DISPATCHED, AssignmentStatus.IN_TRANSIT, AssignmentStatus.PARTIALLY_DELIVERED,
]


def detect_operational_gaps(db: Session) -> List[GapAlertOut]:
    """
    Automated rule-based spatial gap and aid duplication detection engine.

    Works from reports that are still live: rejected and resolved ones are not
    need. Reports without a known upazila are skipped, because an alert has to
    point somewhere.
    """
    alerts: List[GapAlertOut] = []
    now = datetime.now(timezone.utc)

    report_query = db.query(CommunityReport).filter(
        CommunityReport.upazila.isnot(None),
        CommunityReport.status.in_(OPEN_STATUSES + [ReportStatus.IN_PROGRESS]),
    )
    verification_query = db.query(VerificationRecord).join(VerificationRecord.institution).filter(
        VerificationRecord.status == VerificationStatus.VERIFIED
    )
    assignment_query = db.query(ReliefAssignment)

    by_area: Dict[Tuple[str, str], List[CommunityReport]] = {}
    for report in report_query.all():
        by_area.setdefault((report.district or "", report.upazila), []).append(report)
    verified_upazilas = {v.institution.upazila.lower() for v in verification_query.all()}
    assignments = assignment_query.all()

    for (district, upazila), reports in by_area.items():
        waiting = [r for r in reports if r.status in OPEN_STATUSES and r.assignment_id is None]
        report_count = len(waiting)
        waiting_hh = sum(r.households_affected or 0 for r in waiting)
        est_hh = sum(r.households_affected or 0 for r in reports)
        households_text = f"{waiting_hh} households" if waiting_hh else "number of households not stated"
        is_verified = upazila.lower() in verified_upazilas or any(
            r.status in (ReportStatus.VERIFIED, ReportStatus.PARTIALLY_VERIFIED) for r in waiting
        )
        area_assignments = [a for a in assignments if a.destination_upazila.lower() == upazila.lower()]
        active_assignments = [a for a in area_assignments if a.status in ACTIVE_ASSIGNMENT_STATUSES]
        completed_assignments = [a for a in area_assignments if a.status == AssignmentStatus.DELIVERED]

        total_delivered_food = 0
        total_delivered_water = 0
        for ca in completed_assignments:
            for deliv in ca.deliveries:
                for itm in deliv.items:
                    if itm.resource_category.value == "FOOD":
                        total_delivered_food += itm.quantity_delivered
                    elif itm.resource_category.value == "WATER":
                        total_delivered_water += itm.quantity_delivered

        total_allocated_food = 0
        total_allocated_water = 0
        for asg in active_assignments:
            try:
                items = json.loads(asg.allocated_resources)
                for itm in items:
                    if itm.get("category") == "FOOD":
                        total_allocated_food += int(itm.get("quantity", 0))
                    elif itm.get("category") == "WATER":
                        total_allocated_water += int(itm.get("quantity", 0))
            except Exception:
                pass

        # RULE A: CRITICAL GAP (Verified need still waiting + 0 active assignments)
        if report_count and (is_verified or report_count >= 5) and not active_assignments:
            alerts.append(
                GapAlertOut(
                    id=f"GAP_CRIT_{upazila.upper()}",
                    gap_type=GapType.CRITICAL_GAP,
                    severity=SeverityLevel.CRITICAL,
                    title=f"Critical Aid Gap: {upazila}, {district}",
                    district=district,
                    upazila=upazila,
                    report_count=report_count,
                    verified_households_affected=waiting_hh,
                    assigned_providers_count=0,
                    allocated_food_packages=0,
                    allocated_water_units=0,
                    delivered_food_packages=0,
                    delivered_water_units=0,
                    description=f"{report_count} open reports ({households_text}) in {upazila} have no relief provider assigned.",
                    recommended_action="Match & assign relief provider immediately.",
                    action_type="ASSIGN_PROVIDER"
                )
            )

        # RULE B: VERIFICATION GAP (High reports + No Verification)
        elif report_count >= 4 and not is_verified and len(active_assignments) == 0:
            alerts.append(
                GapAlertOut(
                    id=f"GAP_VERIF_{upazila.upper()}",
                    gap_type=GapType.VERIFICATION_GAP,
                    severity=SeverityLevel.SEVERE,
                    title=f"Verification Gap: {upazila}, {district}",
                    district=district,
                    upazila=upazila,
                    report_count=report_count,
                    verified_households_affected=waiting_hh,
                    assigned_providers_count=0,
                    allocated_food_packages=0,
                    allocated_water_units=0,
                    delivered_food_packages=0,
                    delivered_water_units=0,
                    description=f"{report_count} incoming distress reports from {upazila} lack local institutional ground-truth verification.",
                    recommended_action="Contact local schools or colleges for situation check.",
                    action_type="VERIFY_AREA"
                )
            )

        # RULE C: AID DUPLICATION ALERT (> 2 providers + > 150% estimated food demand)
        if len(active_assignments) >= 2 and 0 < est_hh * 3 < total_allocated_food:
            alerts.append(
                GapAlertOut(
                    id=f"GAP_DUP_{upazila.upper()}",
                    gap_type=GapType.AID_DUPLICATION,
                    severity=SeverityLevel.MODERATE,
                    title=f"Possible Aid Duplication: {upazila}, {district}",
                    district=district,
                    upazila=upazila,
                    report_count=report_count,
                    verified_households_affected=est_hh,
                    assigned_providers_count=len(active_assignments),
                    allocated_food_packages=total_allocated_food,
                    allocated_water_units=total_allocated_water,
                    delivered_food_packages=total_delivered_food,
                    delivered_water_units=total_delivered_water,
                    description=f"{len(active_assignments)} active assignments carry {total_allocated_food} food packages for {est_hh} households in {upazila}, potentially over-serving this sector while adjacent zones wait.",
                    recommended_action="Review operational coverage & consider re-routing squads.",
                    action_type="REVIEW_COVERAGE"
                )
            )

    # RULE D: RESPONSE GAP (Active assignment overdue)
    all_active_assignments = [
        a for a in assignments if a.status in (AssignmentStatus.DISPATCHED, AssignmentStatus.IN_TRANSIT)
    ]

    for asg in all_active_assignments:
        if asg.expected_delivery_time:
            exp_time = asg.expected_delivery_time.replace(tzinfo=timezone.utc) if asg.expected_delivery_time.tzinfo is None else asg.expected_delivery_time
            if now > exp_time:
                diff_hours = int((now - exp_time).total_seconds() / 3600)
                alerts.append(
                    GapAlertOut(
                        id=f"GAP_RESP_{asg.id}",
                        gap_type=GapType.RESPONSE_GAP,
                        severity=SeverityLevel.SEVERE,
                        title=f"Response Overdue: Operation #{asg.id} -> {asg.destination_upazila}",
                        district=asg.destination_district,
                        upazila=asg.destination_upazila,
                        report_count=len(asg.reports),
                        verified_households_affected=asg.target_households or 0,
                        assigned_providers_count=1,
                        allocated_food_packages=0,
                        allocated_water_units=0,
                        delivered_food_packages=0,
                        delivered_water_units=0,
                        description=f"Relief convoy dispatched by {asg.provider.name if asg.provider else 'Provider'} to {asg.destination_upazila} is overdue by {diff_hours} hours.",
                        recommended_action="Contact field convoy & confirm in-transit obstacles.",
                        action_type="EXPEDITE_DISPATCH"
                    )
                )

    return alerts
