"""Security, RBAC, phone redaction, webhook signature, and production config tests."""

import json
import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.sms.provider import compute_infobip_signature, compute_twilio_signature


# ── 1. Public Registration & Admin Provisioning ─────────────────────────────


@pytest.mark.parametrize("role", ["ADMIN", "OPERATOR", "VERIFIER", "RELIEF_PROVIDER"])
def test_public_registration_rejects_privileged_roles(client, role):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"attacker_{role.lower()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Unauthorized Attacker",
            "role": role,
        },
    )
    assert res.status_code == 403, res.text


def test_admin_user_provisioning_requires_admin_role(client, auth_headers_factory):
    payload = {
        "email": "provisioned_op@reliefnet.bd",
        "password": "StrongPassword123!",
        "full_name": "Provisioned Operator",
        "role": "OPERATOR",
    }
    # Anonymous -> 401
    assert client.post("/api/v1/auth/users", json=payload).status_code == 401
    # Non-admin (OPERATOR / VIEWER) -> 403
    op_headers = auth_headers_factory("OPERATOR")
    viewer_headers = auth_headers_factory("VIEWER")
    assert client.post("/api/v1/auth/users", json=payload, headers=op_headers).status_code == 403
    assert client.post("/api/v1/auth/users", json=payload, headers=viewer_headers).status_code == 403
    # Admin -> 201
    admin_headers = auth_headers_factory("ADMIN")
    res = client.post("/api/v1/auth/users", json=payload, headers=admin_headers)
    assert res.status_code == 201, res.text
    assert res.json()["role"] == "OPERATOR"


# ── 2. Unauthenticated & Wrong-Role Rejections Across Endpoints ─────────────


def test_unauthenticated_requests_rejected_on_sensitive_and_write_endpoints(client):
    get_endpoints = [
        "/api/v1/audit",
        "/api/v1/gaps",
        "/api/v1/gaps/export/csv",
        "/api/v1/reports",
        "/api/v1/reports/1",
        "/api/v1/reports/export/csv",
        "/api/v1/reports/export/geojson",
        "/api/v1/sms/messages",
        "/api/v1/verification",
        "/api/v1/verification/signals",
        "/api/v1/assignments",
        "/api/v1/assignments/1",
        "/api/v1/deliveries",
        "/api/v1/providers",
        "/api/v1/providers/1",
        "/api/v1/institutions",
        "/api/v1/institutions/1",
        "/api/v1/institutions/1/communications",
        "/api/v1/overview/metrics",
        "/api/v1/overview/recent-activity",
    ]
    for path in get_endpoints:
        res = client.get(path)
        assert res.status_code == 401, f"GET {path} returned {res.status_code}"

    post_endpoints = [
        ("/api/v1/sms/simulate", {"sender": "+8801700000000", "message": "Help"}),
        ("/api/v1/reports", {"raw_message": "Flood help"}),
        ("/api/v1/verification", {"institution_id": 1, "reported_condition": "SAFE"}),
        (
            "/api/v1/assignments",
            {
                "provider_id": 1,
                "destination_division": "Chittagong",
                "destination_district": "Feni",
                "destination_upazila": "Sonagazi",
                "allocated_resources": "[]",
            },
        ),
        (
            "/api/v1/deliveries",
            {"assignment_id": 1, "people_served": 10, "households_served": 3, "items": []},
        ),
        (
            "/api/v1/providers",
            {
                "name": "Fake Org",
                "type": "LOCAL_NGO",
                "contact_person": "X",
                "phone": "+8801700000000",
            },
        ),
    ]
    for path, body in post_endpoints:
        res = client.post(path, json=body)
        assert res.status_code == 401, f"POST {path} returned {res.status_code}"

    assert (
        client.patch("/api/v1/assignments/1/status", json={"status": "DISPATCHED"}).status_code
        == 401
    )
    assert client.delete("/api/v1/providers/1").status_code == 401


def test_role_enforcement_on_protected_endpoints(client, auth_headers_factory):
    viewer = auth_headers_factory("VIEWER")
    provider = auth_headers_factory("RELIEF_PROVIDER")
    verifier = auth_headers_factory("VERIFIER")
    operator = auth_headers_factory("OPERATOR")

    # Viewer cannot access exports, audit, SMS center, signals, or operational lists/writes
    for path in (
        "/api/v1/audit",
        "/api/v1/gaps/export/csv",
        "/api/v1/reports/export/csv",
        "/api/v1/reports/export/geojson",
        "/api/v1/sms/messages",
        "/api/v1/verification",
        "/api/v1/verification/signals",
        "/api/v1/assignments",
        "/api/v1/deliveries",
        "/api/v1/overview/recent-activity",
        "/api/v1/institutions/1/communications",
    ):
        assert client.get(path, headers=viewer).status_code == 403, f"VIEWER GET {path}"

    # Viewer cannot write assignments, deliveries, verification, providers, or SMS simulate
    assert (
        client.post(
            "/api/v1/sms/simulate",
            json={"sender": "+8801700000000", "message": "Help"},
            headers=viewer,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/verification",
            json={"institution_id": 1, "reported_condition": "SAFE"},
            headers=viewer,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/assignments",
            json={
                "provider_id": 1,
                "destination_division": "Chittagong",
                "destination_district": "Feni",
                "destination_upazila": "Sonagazi",
                "allocated_resources": "[]",
            },
            headers=viewer,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/deliveries",
            json={"assignment_id": 1, "people_served": 10, "households_served": 3, "items": []},
            headers=viewer,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/providers",
            json={
                "name": "Viewer Org",
                "type": "LOCAL_NGO",
                "contact_person": "V",
                "phone": "+8801700000000",
            },
            headers=viewer,
        ).status_code
        == 403
    )

    # RELIEF_PROVIDER cannot create assignments, verify institutions, view audit, or export citizen CSV
    assert client.get("/api/v1/audit", headers=provider).status_code == 403
    assert client.get("/api/v1/reports/export/csv", headers=provider).status_code == 403
    assert client.get("/api/v1/sms/messages", headers=provider).status_code == 403
    assert (
        client.post(
            "/api/v1/verification",
            json={"institution_id": 1, "reported_condition": "SAFE"},
            headers=provider,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/assignments",
            json={
                "provider_id": 1,
                "destination_division": "Chittagong",
                "destination_district": "Feni",
                "destination_upazila": "Sonagazi",
                "allocated_resources": "[]",
            },
            headers=provider,
        ).status_code
        == 403
    )
    assert client.delete("/api/v1/providers/1", headers=provider).status_code == 403

    # VERIFIER cannot create assignments, confirm deliveries, simulate SMS, or view audit
    assert client.get("/api/v1/audit", headers=verifier).status_code == 403
    assert (
        client.post(
            "/api/v1/assignments",
            json={
                "provider_id": 1,
                "destination_division": "Chittagong",
                "destination_district": "Feni",
                "destination_upazila": "Sonagazi",
                "allocated_resources": "[]",
            },
            headers=verifier,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/deliveries",
            json={"assignment_id": 1, "people_served": 10, "households_served": 3, "items": []},
            headers=verifier,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/sms/simulate",
            json={"sender": "+8801700000000", "message": "Help"},
            headers=verifier,
        ).status_code
        == 403
    )

    # OPERATOR CAN read gaps, audit, CSV exports
    assert client.get("/api/v1/gaps", headers=operator).status_code == 200
    assert client.get("/api/v1/audit", headers=operator).status_code == 200
    assert client.get("/api/v1/reports/export/csv", headers=operator).status_code == 200


# ── 3. Phone Number Redaction ───────────────────────────────────────────────


def test_phone_numbers_are_protected_from_unauthorized_roles(client, auth_headers_factory):
    operator = auth_headers_factory("OPERATOR")
    verifier = auth_headers_factory("VERIFIER")
    provider = auth_headers_factory("RELIEF_PROVIDER")
    viewer = auth_headers_factory("VIEWER")

    # Seed a report with a citizen sender phone and a provider with a contact phone
    rep = client.post(
        "/api/v1/reports",
        json={
            "sender_phone": "+8801711998877",
            "raw_message": "Sonagazi water rising fast",
            "upazila": "Sonagazi",
            "district": "Feni",
        },
        headers=operator,
    )
    assert rep.status_code == 201
    report_id = rep.json()["id"]

    prov = client.post(
        "/api/v1/providers",
        json={
            "name": "Phone Check NGO",
            "type": "LOCAL_NGO",
            "contact_person": "Lead",
            "phone": "+8801812345678",
        },
        headers=operator,
    )
    assert prov.status_code == 201
    prov_id = prov.json()["id"]

    # OPERATOR and VERIFIER see citizen sender_phone; VIEWER and RELIEF_PROVIDER do not
    assert client.get(f"/api/v1/reports/{report_id}", headers=operator).json()["sender_phone"] == "+8801711998877"
    assert client.get(f"/api/v1/reports/{report_id}", headers=verifier).json()["sender_phone"] == "+8801711998877"
    assert client.get(f"/api/v1/reports/{report_id}", headers=provider).json()["sender_phone"] is None
    assert client.get(f"/api/v1/reports/{report_id}", headers=viewer).json()["sender_phone"] is None

    # VIEWER does not see institution or provider phone numbers
    inst_viewer = client.get("/api/v1/institutions?upazila=Sonagazi", headers=viewer).json()
    assert inst_viewer and all(i["phone"] is None for i in inst_viewer)
    inst_verifier = client.get("/api/v1/institutions?upazila=Sonagazi", headers=verifier).json()
    assert any(i["phone"] for i in inst_verifier)

    assert client.get(f"/api/v1/providers/{prov_id}", headers=viewer).json()["phone"] == ""
    assert client.get(f"/api/v1/providers/{prov_id}", headers=operator).json()["phone"] == "+8801812345678"


# ── 4. Twilio & Infobip Webhook Signature Verification ──────────────────────


def test_sms_webhook_requires_valid_twilio_or_infobip_signature(client, monkeypatch):
    from backend.app.core.config import settings

    secret = "test-webhook-hmac-secret-value-2026"
    monkeypatch.setattr(settings, "SMS_WEBHOOK_SECRET", secret)

    form_data = {
        "From": "+8801712345678",
        "Body": "Sonagazi e pani barse, 10 poribar khabar dorkar",
        "MessageSid": "SM_TEST_001",
    }

    # 1. Missing signature -> 401
    res_missing = client.post("/api/v1/sms/webhook", data=form_data)
    assert res_missing.status_code == 401

    # 2. Invalid signature -> 403
    res_bad = client.post(
        "/api/v1/sms/webhook",
        data=form_data,
        headers={"X-Twilio-Signature": "invalid-signature=="},
    )
    assert res_bad.status_code == 403

    # 3. Valid Twilio X-Twilio-Signature -> 200
    webhook_url = "http://testserver/api/v1/sms/webhook"
    twilio_sig = compute_twilio_signature(webhook_url, form_data, secret)
    res_twilio = client.post(
        "/api/v1/sms/webhook",
        data=form_data,
        headers={"X-Twilio-Signature": twilio_sig},
    )
    assert res_twilio.status_code == 200, res_twilio.text
    assert res_twilio.json()["report_id"] is not None

    # 4. Valid Infobip X-Infobip-Signature (JSON body) -> 200
    infobip_payload = json.dumps(
        {
            "results": [
                {
                    "from": "+8801812345000",
                    "text": "Parshuram e boat dorkar, 15 family trapped",
                    "messageId": "INF_TEST_001",
                }
            ]
        }
    ).encode("utf-8")
    infobip_sig = f"sha256={compute_infobip_signature(infobip_payload, secret)}"
    res_infobip = client.post(
        "/api/v1/sms/webhook",
        content=infobip_payload,
        headers={
            "Content-Type": "application/json",
            "X-Infobip-Signature": infobip_sig,
        },
    )
    assert res_infobip.status_code == 200, res_infobip.text
    assert res_infobip.json()["report_id"] is not None

    # 5. Tampered JSON body with old Infobip signature -> 403
    tampered_payload = infobip_payload.replace(b"Parshuram", b"Sonagazi ")
    res_tampered = client.post(
        "/api/v1/sms/webhook",
        content=tampered_payload,
        headers={
            "Content-Type": "application/json",
            "X-Infobip-Signature": infobip_sig,
        },
    )
    assert res_tampered.status_code == 403


def test_sms_webhook_rejects_when_secret_unconfigured(client, monkeypatch):
    from backend.app.core.config import settings

    monkeypatch.setattr(settings, "SMS_WEBHOOK_SECRET", "")
    monkeypatch.setattr(settings, "SMS_API_SECRET", "")

    res = client.post(
        "/api/v1/sms/webhook",
        data={"From": "+8801712345678", "Body": "Help"},
        headers={"X-Twilio-Signature": "anything"},
    )
    assert res.status_code == 403


# ── 5. Production Security Configuration Guards ─────────────────────────────


def test_production_config_rejects_default_secrets_and_wildcard_cors():
    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET="super-secret-reliefnet-jwt-key-change-in-production-min-32-chars",
            SMS_WEBHOOK_SECRET="valid-webhook-secret-12345",
            CORS_ORIGINS=["https://reliefnet.example.com"],
        )

    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET="a_very_strong_random_jwt_secret_over_32_characters_long",
            SMS_WEBHOOK_SECRET="",
            CORS_ORIGINS=["https://reliefnet.example.com"],
        )

    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET="a_very_strong_random_jwt_secret_over_32_characters_long",
            SMS_WEBHOOK_SECRET="valid-webhook-secret-12345",
            CORS_ORIGINS=["*"],
        )

    valid_prod = Settings(
        ENVIRONMENT="production",
        JWT_SECRET="a_very_strong_random_jwt_secret_over_32_characters_long",
        SMS_WEBHOOK_SECRET="valid-webhook-secret-12345",
        CORS_ORIGINS=["https://reliefnet.example.com"],
    )
    assert valid_prod.ENVIRONMENT == "production"
