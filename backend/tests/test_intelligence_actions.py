"""The intelligence panel's actions: triage order, dispatch plans, message analysis."""

import json
from datetime import datetime, timedelta, timezone

from backend.app.models.enums import (
    ProviderType, ReportSource, ReportStatus, ResourceCategory, SeverityLevel,
)
from backend.app.models.provider import ReliefProvider, ReliefResource
from backend.app.models.report import CommunityReport
from backend.app.services.intake_service import add_report_from_message


def _report(db, rid, upazila="PlanSector", needs="Food", hh=10, severity=SeverityLevel.MODERATE, **kw):
    kw.setdefault("raw_message", "help")
    kw.setdefault("confirmed_fields", "needs,people,severity,trapped")  # as if staff entered them
    db.add(CommunityReport(
        id=rid, source=ReportSource.SMS, division="Chittagong", district="Feni", upazila=upazila,
        need_type=needs, severity=severity, households_affected=hh, people_affected=hh * 4,
        status=ReportStatus.UNVERIFIED, location_confidence="HIGH", **kw,
    ))
    db.flush()


def _provider(db, pid, **stock):
    db.add(ReliefProvider(
        id=pid, name=f"P{pid}", type=ProviderType.LOCAL_NGO, contact_person="L", phone="0",
        operating_upazilas='["PlanSector"]', is_verified=True, is_available=True,
    ))
    for category, qty in stock.items():
        db.add(ReliefResource(
            provider_id=pid, category=ResourceCategory(category), item_name=f"{category} item",
            available_qty=qty, reserved_qty=0, delivered_qty=0, unit="units",
        ))
    db.flush()


def _plan(client, headers, pid):
    res = client.get("/api/v1/intelligence/recommendations?upazila=PlanSector", headers=headers)
    assert res.status_code == 200, res.text
    return next(p for p in res.json()["providers"] if p["provider_id"] == pid)["plan"]


def test_old_critical_report_is_not_cut_from_the_queue(client, db_session, auth_headers_factory):
    headers = auth_headers_factory("OPERATOR")
    _report(db_session, 96001, severity=SeverityLevel.CRITICAL, is_trapped=True,
            created_at=datetime.now(timezone.utc) - timedelta(days=3))
    for i in range(3):
        _report(db_session, 96002 + i, severity=SeverityLevel.LOW)
    body = client.get("/api/v1/intelligence/dashboard?upazila=PlanSector&limit=2", headers=headers).json()
    assert body["triage"]["items"][0]["report_id"] == 96001
    assert len(body["triage"]["items"]) == 2
    assert body["triage"]["queue_length"] == 4


def test_report_without_a_location_does_not_break_the_dashboard(client, db_session, auth_headers_factory):
    _report(db_session, 96010, upazila=None)
    res = client.get("/api/v1/intelligence/dashboard", headers=auth_headers_factory("OPERATOR"))
    assert res.status_code == 200


def test_plan_takes_urgent_reports_first_and_leaves_out_what_does_not_fit(
    client, db_session, auth_headers_factory
):
    headers = auth_headers_factory("OPERATOR")
    _report(db_session, 96020, hh=10)
    _report(db_session, 96021, hh=10, severity=SeverityLevel.CRITICAL, is_trapped=True)
    _report(db_session, 96022, hh=5, needs="Food, Medicine", severity=SeverityLevel.CRITICAL)
    _provider(db_session, 96029, FOOD=15)
    plan = _plan(client, headers, 96029)
    # 96022 needs medicine nobody here holds; 96020 no longer fits after 96021.
    assert plan["report_ids"] == [96021]
    assert plan["open_report_count"] == 3
    assert [(a["category"], a["quantity"]) for a in plan["allocation"]] == [("FOOD", 10)]


def test_plan_can_be_dispatched_once(client, db_session, auth_headers_factory):
    headers = auth_headers_factory("OPERATOR")
    _report(db_session, 96030, hh=10, needs="Food, Clean Water")
    _provider(db_session, 96039, FOOD=100, WATER=100)
    plan = _plan(client, headers, 96039)
    body = {k: v for k, v in plan.items() if k not in ("allocation", "open_report_count")}
    body.update(provider_id=96039, allocated_resources=json.dumps(plan["allocation"]))

    assert client.post("/api/v1/assignments", json=body, headers=headers).status_code == 201
    again = client.post("/api/v1/assignments", json=body, headers=headers)
    assert again.status_code == 409
    assert "#96030" in again.json()["detail"]

    stock = client.get("/api/v1/providers/96039", headers=headers).json()["resources"]
    assert {r["category"]: (r["available_qty"], r["reserved_qty"]) for r in stock} == {
        "FOOD": (90, 10), "WATER": (70, 30),
    }


def test_analysis_reports_its_parser_and_what_it_assumed(client, db_session, auth_headers_factory, monkeypatch):
    monkeypatch.setattr("backend.app.nlp.inference._model_enabled", lambda: False)
    headers = auth_headers_factory("OPERATOR")
    _report(db_session, 96040, raw_message="Parshuram e 20 poribar, boat lagbe")
    _report(db_session, 96041, raw_message="please come")

    clear = client.get("/api/v1/intelligence/analyze/96040", headers=headers).json()
    assert clear["parser"] == "RULES"
    assert clear["missing_fields"] == []
    assert clear["extracted"]["upazila"] == "Parshuram"
    assert clear["extracted"]["households_affected"] == 20

    vague = client.get("/api/v1/intelligence/analyze/96041", headers=headers).json()
    assert set(vague["missing_fields"]) == {"location", "needs", "people"}
    assert vague["extracted"]["upazila"] is None
    assert vague["extracted"]["households_affected"] is None
    assert vague["extracted"]["need_type"] == ""
    assert vague["extracted"]["is_trapped"] is False

    assert client.get("/api/v1/intelligence/analyze/1", headers={}).status_code == 401
    assert client.get("/api/v1/intelligence/analyze/999999", headers=headers).status_code == 404


def _message(db, text, demo):
    report, _ = add_report_from_message(db, body=text, sender=None, source=ReportSource.SMS, is_demo_data=demo)
    return report


def test_message_stores_only_what_it_states(db_session):
    report = _message(db_session, "please come", False)
    for field in ("division", "district", "upazila", "latitude", "need_type",
                  "people_affected", "households_affected", "sender_phone"):
        assert getattr(report, field) is None, field


def test_panel_shows_samples_but_never_plans_real_stock_for_them(client, db_session, auth_headers_factory):
    headers = auth_headers_factory("OPERATOR")
    sample = _message(db_session, "Senbagh e 20 poribar, khabar lagbe", True)
    real = _message(db_session, "Senbagh bazar, 5 family food dorkar", False)
    for provider_id, demo in ((96081, True), (96082, False)):
        _provider(db_session, provider_id, FOOD=500)
        provider = db_session.get(ReliefProvider, provider_id)
        provider.operating_upazilas = '["Senbagh"]'
        provider.is_demo_data = demo
    db_session.flush()

    body = client.get("/api/v1/intelligence/dashboard?upazila=Senbagh", headers=headers).json()
    assert {i["report_id"] for i in body["triage"]["items"]} == {sample.id, real.id}
    recs = client.get("/api/v1/intelligence/recommendations?upazila=Senbagh", headers=headers).json()
    found = {p["provider_id"]: (p["is_demo_data"], p["plan"]["report_ids"])
             for p in recs["providers"] if p["provider_id"] in (96081, 96082)}
    assert found == {96081: (True, [sample.id]), 96082: (False, [real.id])}


def test_report_without_headcount_adds_no_invented_quantity(client, db_session, auth_headers_factory):
    headers = auth_headers_factory("OPERATOR")
    _report(db_session, 96060, hh=0)
    _provider(db_session, 96069, FOOD=500)
    row = client.get(
        "/api/v1/intelligence/dashboard?upazila=PlanSector", headers=headers
    ).json()["forecast"]["rows"][0]
    assert row["required_quantity"] == 0
    assert row["reports_without_headcount"] == 1
    res = client.get("/api/v1/intelligence/recommendations?upazila=PlanSector", headers=headers).json()
    assert res["providers"] == []


def test_rejected_reports_are_not_a_gap(client, db_session, auth_headers_factory):
    headers = auth_headers_factory("OPERATOR")
    for i in range(5):
        _report(db_session, 96070 + i, hh=0)
    path = "/api/v1/intelligence/dashboard?upazila=PlanSector"
    gaps = client.get(path, headers=headers).json()["gaps"]
    assert [g["gap_type"] for g in gaps] == ["CRITICAL_GAP"]
    assert "number of households not stated" in gaps[0]["description"]
    db_session.query(CommunityReport).filter(CommunityReport.id >= 96070).update(
        {"status": ReportStatus.REJECTED}
    )
    db_session.flush()
    assert client.get(path, headers=headers).json()["gaps"] == []


def test_upgrade_marks_old_sample_rows(tmp_path):
    from sqlalchemy import create_engine, text

    from backend.app.core.database import upgrade_schema

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    upgrade_schema(engine)
    row = (
        "INSERT INTO community_reports (id, source, raw_message, reporter_name, notes, location_confidence, "
        "severity, is_water_available, is_food_available, is_medical_needed, is_trapped, status, created_at, "
        "updated_at) VALUES (:id, 'SMS', 'm', :name, :notes, 'LOW', 'LOW', 1, 1, 0, 0, 'UNVERIFIED', "
        "'2026-01-01', '2026-01-01')"
    )
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE community_reports DROP COLUMN is_demo_data"))
        for sms_id, sid in ((1, "SIM_9"), (2, "SMxyz")):
            conn.execute(text(
                "INSERT INTO sms_messages (id, message_sid, sender, recipient, body, direction, is_processed, "
                "received_at) VALUES (:i, :s, 'a', 'b', 'c', 'INBOUND', 1, '2026-01-01')"
            ), {"i": sms_id, "s": sid})
        conn.execute(text(row), {"id": 1, "name": "Local Resident", "notes": None})
        conn.execute(text(row), {"id": 2, "name": "x", "notes": "Ingested via SMS Pipeline (Message ID #1)"})
        conn.execute(text(row), {"id": 3, "name": "x", "notes": "Ingested via SMS Pipeline (Message ID #2)"})
    upgrade_schema(engine)
    upgrade_schema(engine)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, is_demo_data FROM community_reports ORDER BY id")).all()
    assert [(i, bool(d)) for i, d in rows] == [(1, True), (2, True), (3, False)]
    engine.dispose()


def _dispatch(client, headers, pid, **extra):
    res = client.post("/api/v1/assignments", headers=headers, json={
        "provider_id": pid, "destination_division": "Chittagong", "destination_district": "Feni",
        "destination_upazila": "PlanSector",
        "allocated_resources": json.dumps([{"category": "FOOD", "item_name": "FOOD item", "quantity": 1}]), **extra,
    })
    assert res.status_code == 201, res.text
    return res.json()["priority"]


def test_dispatch_priority_follows_the_reports_it_serves(client, db_session, auth_headers_factory):
    headers = auth_headers_factory("OPERATOR")
    _provider(db_session, 96109, FOOD=50)
    assert _dispatch(client, headers, 96109) == "MEDIUM"  # nothing waiting there
    _report(db_session, 96100, hh=1, severity=SeverityLevel.LOW)
    _report(db_session, 96101, hh=60, needs="Boat Rescue, Medicine", severity=SeverityLevel.CRITICAL, is_trapped=True)
    shown = {i["report_id"]: i["priority"] for i in client.get(
        "/api/v1/intelligence/dashboard?upazila=PlanSector", headers=headers).json()["triage"]["items"]}
    assert shown[96101] == "CRITICAL" != shown[96100]
    assert _dispatch(client, headers, 96109, report_ids=[96100]) == shown[96100]
    assert _dispatch(client, headers, 96109) == "CRITICAL"  # takes what is still waiting in the area
    assert _dispatch(client, headers, 96109, priority="HIGH") == "HIGH"  # a person can still choose


def test_sample_reports_do_not_set_a_real_dispatch_priority(client, db_session, auth_headers_factory):
    _provider(db_session, 96119, FOOD=50)
    _report(db_session, 96110, hh=60, severity=SeverityLevel.CRITICAL, is_trapped=True, is_demo_data=True)
    assert _dispatch(client, auth_headers_factory("OPERATOR"), 96119) == "MEDIUM"
    assert db_session.get(CommunityReport, 96110).assignment_id is None


def test_dispatch_takes_the_most_urgent_waiting_reports(client, db_session, auth_headers_factory):
    _provider(db_session, 96129, FOOD=50)
    for i in range(6):
        _report(db_session, 96120 + i, hh=1, severity=SeverityLevel.LOW)
    _report(db_session, 96128, hh=60, severity=SeverityLevel.CRITICAL, is_trapped=True)
    assert _dispatch(client, auth_headers_factory("OPERATOR"), 96129) in ("CRITICAL", "HIGH")
    db_session.expire_all()
    taken = [r.id for r in db_session.query(CommunityReport).filter(
        CommunityReport.upazila == "PlanSector", CommunityReport.assignment_id.isnot(None))]
    assert len(taken) == 5 and 96128 in taken
