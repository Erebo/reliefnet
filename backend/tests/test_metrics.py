"""The Intelligence dashboard's numbers, checked against records made here."""

import json
from datetime import datetime, timedelta, timezone

from backend.app.models.assignment import ReliefAssignment
from backend.app.models.delivery import ReliefDelivery
from backend.app.models.enums import (
    AssignmentStatus, ProviderType, ReportSource, ReportStatus, ResourceCategory, SeverityLevel,
)
from backend.app.models.provider import ReliefProvider, ReliefResource
from backend.app.models.report import CommunityReport
from backend.app.services.forecast_service import forecast_summary
from backend.app.services.metrics_service import operational_metrics

NOW = datetime(2026, 12, 26, 6, 0, tzinfo=timezone.utc)  # noon in Bangladesh
AREA = "MetricArea"


def _report(db, rid, hours_ago=1.0, hh=10, status=ReportStatus.UNVERIFIED, severity=SeverityLevel.MODERATE, area=AREA, **kw):
    db.add(CommunityReport(
        id=rid, source=ReportSource.SMS, raw_message="x", upazila=area, need_type="Food", severity=severity,
        status=status, households_affected=hh, people_affected=hh and hh * 4,
        created_at=NOW - timedelta(hours=hours_ago), **kw,
    ))
    db.flush()


def _provider(db, pid, food, areas=(AREA,)):
    db.add(ReliefProvider(id=pid, name=f"P{pid}", type=ProviderType.LOCAL_NGO, contact_person="L", phone="0",
                          operating_upazilas=json.dumps(areas), is_verified=True, is_available=True))
    db.add(ReliefResource(provider_id=pid, category=ResourceCategory.FOOD, item_name="Food", available_qty=food, unit="packs"))
    db.flush()


def _assignment(db, aid, pid, status, hours_ago, delivered_ago=None):
    db.add(ReliefAssignment(
        id=aid, provider_id=pid, destination_division="D", destination_district="D", destination_upazila=AREA,
        status=status, allocated_resources="[]", created_at=NOW - timedelta(hours=hours_ago),
        delivered_at=None if delivered_ago is None else NOW - timedelta(hours=delivered_ago),
    ))
    db.flush()


def _metrics(db, area=AREA):
    return operational_metrics(db, forecast_summary(db, upazila=area)["rows"], area, now=NOW)


def test_nothing_recorded_gives_no_invented_figures(db_session):
    m = _metrics(db_session)
    assert (m["waiting"], m["people_waiting"], m["people_reached"]) == (0, 0, 0)
    assert m["oldest"] is None and m["minutes_to_assign"] is None and m["minutes_to_deliver"] is None
    assert m["stock"] == [] and m["areas"] == []


def test_waiting_counts_leave_out_served_and_closed_reports(db_session):
    db = db_session
    _provider(db, 97001, food=5)
    _assignment(db, 97001, 97001, AssignmentStatus.DELIVERED, hours_ago=4, delivered_ago=1)
    _assignment(db, 97002, 97001, AssignmentStatus.IN_TRANSIT, hours_ago=1)
    _assignment(db, 97003, 97001, AssignmentStatus.CANCELLED, hours_ago=30, delivered_ago=0)
    db.add(ReliefDelivery(assignment_id=97001, people_served=40, households_served=10))
    _report(db, 97001, 9, severity=SeverityLevel.CRITICAL)
    _report(db, 97002, 2, hh=None, status=ReportStatus.VERIFIED)
    _report(db, 97003, 6, status=ReportStatus.RESOLVED, assignment_id=97001)
    _report(db, 97004, 3, status=ReportStatus.IN_PROGRESS, assignment_id=97002)
    _report(db, 97005, 50, status=ReportStatus.REJECTED)
    _report(db, 97006, 1, area="OtherMetricArea")
    m = _metrics(db)
    assert (m["waiting"], m["urgent"], m["people_waiting"], m["without_headcount"], m["to_verify"]) == (2, 1, 40, 1, 1)
    assert m["oldest"] == {"report_id": 97001, "minutes": 540}
    assert m["progress"] == {"to_verify": 1, "verified": 1, "being_served": 1, "resolved": 1, "rejected": 1}
    assert (m["under_way"], m["deliveries"], m["people_reached"]) == (1, 1, 40)
    assert m["minutes_to_assign"] == 120  # both took two hours
    assert m["minutes_to_deliver"] == 180  # the cancelled one does not count
    assert m["stock"] == [{"category": "FOOD", "required": 10, "free": 5}]
    assert m["areas"][0]["short_of_stock"] and m["areas_short"] == 1


def test_stock_of_a_provider_in_two_areas_counts_once(db_session):
    db = db_session
    _provider(db, 97010, food=100, areas=(AREA, "SecondMetricArea"))
    _report(db, 97010)
    _report(db, 97011, area="SecondMetricArea")
    rows = [r for a in (AREA, "SecondMetricArea") for r in forecast_summary(db, upazila=a)["rows"]]
    assert operational_metrics(db, rows, now=NOW)["stock"] == [{"category": "FOOD", "required": 20, "free": 100}]


def test_reports_are_grouped_by_bangladesh_day(db_session):
    _report(db_session, 97020, hours_ago=11.5)  # 00:30 today in Bangladesh, still yesterday in UTC
    _report(db_session, 97021, hours_ago=24 * 5)
    received = _metrics(db_session)["received"]
    assert received["bucket_hours"] == 24 and len(received["buckets"]) == 14
    assert received["buckets"][-1] == {"start": "2026-12-26T00:00:00+06:00", "count": 1}
    assert sum(b["count"] for b in received["buckets"]) == 2


def test_two_days_of_reports_are_shown_by_the_hour(db_session):
    _report(db_session, 97030, hours_ago=0)
    _report(db_session, 97031, hours_ago=44)
    received = _metrics(db_session)["received"]
    assert received["bucket_hours"] == 3 and sum(b["count"] for b in received["buckets"]) == 2
    assert received["buckets"][-1]["count"] == 1


def test_dashboard_sends_the_metrics(client, db_session, auth_headers_factory):
    _report(db_session, 97040)
    body = client.get(f"/api/v1/intelligence/dashboard?upazila={AREA}", headers=auth_headers_factory("VIEWER")).json()
    assert body["metrics"]["waiting"] == body["triage"]["queue_length"] == 1
