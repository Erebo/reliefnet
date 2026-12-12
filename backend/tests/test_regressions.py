"""Regression tests for bugs found during end-to-end API verification.

Each test here pins down a defect that was reachable through the public API
but was not covered by the existing suites.
"""

import json


def _login_admin(client):
    """Register and sign in an admin, returning auth headers."""
    client.post("/api/v1/auth/register", json={
        "email": "regression_admin@reliefnet.bd",
        "password": "regression123",
        "full_name": "Regression Admin",
        "role": "ADMIN",
    })
    res = client.post("/api/v1/auth/login", json={
        "email": "regression_admin@reliefnet.bd",
        "password": "regression123",
    })
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_assignment_auto_link_does_not_crash(client):
    """Creating an assignment without explicit report_ids must not 500.

    The auto-link branch used to call Query.update() after .limit(), which
    SQLAlchemy 2.0 rejects, so every auto-linked dispatch returned a 500.
    """
    headers = _login_admin(client)

    prov_res = client.post("/api/v1/providers", json={
        "name": "Regression Relief Unit",
        "type": "LOCAL_NGO",
        "contact_person": "Test Lead",
        "phone": "+8801811000000",
        "operating_upazilas": '["Sonagazi"]',
    }, headers=headers)
    assert prov_res.status_code == 201
    prov_id = prov_res.json()["id"]

    client.post(f"/api/v1/providers/{prov_id}/resources", json={
        "category": "FOOD",
        "item_name": "Dry Food Packs",
        "available_qty": 200,
        "reserved_qty": 0,
        "delivered_qty": 0,
        "unit": "packages",
    }, headers=headers)

    # An open (unverified) report in the target upazila, so the auto-link
    # branch has a row to attach.
    sms_res = client.post("/api/v1/sms/simulate", json={
        "sender": "+8801811000001",
        "message": "Sonagazi e pani barse, 30 poribar panibondi",
    }, headers=headers)
    assert sms_res.status_code == 200

    # No report_ids -> exercises the auto-link code path.
    assign_res = client.post("/api/v1/assignments", json={
        "provider_id": prov_id,
        "destination_division": "Chittagong",
        "destination_district": "Feni",
        "destination_upazila": "Sonagazi",
        "priority": "CRITICAL",
        "allocated_resources": json.dumps([
            {"category": "FOOD", "item_name": "Dry Food Packs", "quantity": 50, "unit": "packages"},
        ]),
        "target_households": 30,
        "target_people": 120,
    }, headers=headers)

    assert assign_res.status_code == 201, assign_res.text
    body = assign_res.json()
    assert body["status"] == "ASSIGNED"
    assert body["id"] is not None

    # The reservation must still have been applied.
    prov_check = client.get(f"/api/v1/providers/{prov_id}", headers=headers)
    food = next(r for r in prov_check.json()["resources"] if r["category"] == "FOOD")
    assert food["available_qty"] == 150
    assert food["reserved_qty"] == 50


def test_flood_simulations_endpoint_serializes(client):
    """GET /flood/simulations must serialize the ORM rows.

    The response model declared fields (title, affected_upazila) that the
    ORM entity never had, so FastAPI raised ResponseValidationError and the
    endpoint answered 500.
    """
    headers = _login_admin(client)
    res = client.get("/api/v1/flood/simulations", headers=headers)

    assert res.status_code == 200, res.text
    scenarios = res.json()
    assert isinstance(scenarios, list)
    assert len(scenarios) >= 1

    first = scenarios[0]
    # Field names must match the FloodSimulation ORM columns.
    assert first["name"]
    assert first["affected_district"]
    assert isinstance(first["affected_upazilas"], list)
    assert first["affected_upazilas"], "upazila list should decode from the JSON text column"
    assert isinstance(first["water_level_m_est"], (int, float))
    assert first["geojson_polygon"]


def test_verification_reports_are_linked_to_open_reports(client):
    """Verification must cascade VERIFIED status onto local open reports."""
    headers = _login_admin(client)

    sms_res = client.post("/api/v1/sms/simulate", json={
        "sender": "+8801811000002",
        "message": "Sonagazi College e 20 poribar panibondi, khabar nai",
    }, headers=headers)
    assert sms_res.status_code == 200
    report_id = sms_res.json()["report_id"]

    signals = client.get("/api/v1/verification/signals").json()
    target = next(i for s in signals if s["upazila"] == "Sonagazi" for i in s["nearby_institutions"])

    verify_res = client.post("/api/v1/verification", json={
        "institution_id": target["id"],
        "reported_condition": "SEVERELY_FLOODED",
        "status": "VERIFIED",
        "water_level_estimate": "2.1m",
    }, headers=headers)
    assert verify_res.status_code == 201, verify_res.text

    rep = client.get(f"/api/v1/reports/{report_id}").json()
    assert rep["status"] == "VERIFIED"
