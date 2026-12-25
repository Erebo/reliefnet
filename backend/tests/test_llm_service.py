"""LLM reading and ranking. The model is replaced in every test."""

import httpx
import pytest

from backend.app.core.config import settings
from backend.app.models.enums import ReportSource, ReportStatus, SeverityLevel
from backend.app.models.llm_reading import LLMReading
from backend.app.models.report import CommunityReport
from backend.app.services import llm_service as llm

MESSAGE = "Sonagazi te ৩৭ poribar panibondi, khabar nai. Call 01712-345678"


def _report(db, rid=97001, message=MESSAGE, **kw):
    report = CommunityReport(
        id=rid, source=ReportSource.SMS, raw_message=message, upazila="Senbagh", district="Noakhali",
        severity=SeverityLevel.LOW, status=ReportStatus.UNVERIFIED, location_confidence="HIGH",
        sender_phone="+8801712345678", reporter_name="Private Name", **kw,
    )
    db.add(report)
    db.flush()
    return report


@pytest.fixture()
def inline(db_session, monkeypatch):
    """Run the worker at once in the test's own session, with a fake model."""
    sent = []
    answers = {
        "read": lambda i: {
            "id": i["id"], "upazila": "Sonagazi", "district": "Feni", "place_quote": "Sonagazi",
            "needs": [{"need": "Food", "quote": "khabar nai"}, {"need": "Medicine", "quote": "oshudh"}],
            "severity": "CRITICAL", "households": 37, "households_quote": "৩৭ poribar",
            "trapped_quote": "panibondi",
        },
        "rank": lambda i: {"id": i["id"], "urgency": 93, "reason": "37 families are trapped without food."},
    }

    def call(model, kind, items):
        sent.append((kind, items))
        return [answers[kind](i) for i in items]

    def start(jobs):
        try:
            for kind, pending in jobs:
                llm.answer_batch(db_session, kind, pending)
        except llm.LLMUnavailable:
            return "unavailable"
        return "working"

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "_call", call)
    monkeypatch.setattr(llm, "_start", start)
    return sent


def test_ranking_uses_the_llm_and_asks_only_once(client, db_session, auth_headers_factory, inline):
    headers = auth_headers_factory("OPERATOR")
    report = _report(db_session)
    path = "/api/v1/intelligence/dashboard?upazila=Senbagh"
    first = client.get(path, headers=headers).json()["triage"]
    assert first["ai"]["status"] == "working"
    assert first["items"][0]["source"] == "RULES"

    second = client.get(path, headers=headers).json()["triage"]
    item = second["items"][0]
    assert (item["report_id"], item["source"], item["score"], item["priority"]) == (report.id, "LLM", 93, "CRITICAL")
    assert item["rationale"] == "37 families are trapped without food."
    assert second["ai"]["status"] == "ready"
    assert [kind for kind, _ in inline] == ["rank", "read"]

    # Correcting the record changes what matters, so it is ranked again; the message is not re-read.
    res = client.patch(f"/api/v1/reports/{report.id}", json={"households_affected": 90}, headers=headers)
    assert res.json()["confirmed_fields"] == "people"
    client.get(path, headers=headers)
    assert [kind for kind, _ in inline] == ["rank", "read", "rank"]


def test_message_check_keeps_only_what_the_message_says(client, db_session, auth_headers_factory, inline):
    headers = auth_headers_factory("OPERATOR")
    report = _report(db_session)
    path = f"/api/v1/intelligence/analyze/{report.id}"
    assert client.get(path, headers=headers).json()["parser"] != "LLM"
    body = client.get(path, headers=headers).json()
    assert body["parser"] == "LLM"
    x = body["extracted"]
    assert (x["upazila"], x["district"], x["households_affected"], x["people_affected"]) == ("Sonagazi", "Feni", 37, 148)
    assert x["latitude"] is not None
    # "oshudh" is not in the message, so Medicine is dropped.
    assert x["need_type"] == "Food"
    assert body["quotes"]["needs"] == "khabar nai"


def test_personal_details_are_not_sent(db_session, inline):
    llm.lookup(db_session, [_report(db_session)], "rank")
    text = str(inline)
    assert "345678" not in text and "Private Name" not in text
    assert "[phone]" in text and "৩৭ poribar" in text


@pytest.mark.parametrize("text, kept", [
    ("call 01712345678", "call [phone]"), ("+880 1712-345678", "[phone]"), ("০১৭১২৩৪৫৬৭৮ e", "[phone] e"),
    ("37 poribar, 148 jon", "37 poribar, 148 jon"),
])
def test_phone_numbers(text, kept):
    assert llm.without_phone_numbers(text) == kept


def test_unsupported_claims_are_dropped():
    payload = {"message": "please come"}
    read = llm.check_read({
        "upazila": "Sonagazi", "place_quote": "Sonagazi", "needs": [{"need": "Water", "quote": "pani"}],
        "severity": "LOW", "households": 10, "households_quote": "10 poribar",
    }, payload)
    assert (read["upazila"], read["needs"], read["households"]) == (None, [], None)
    # A real quote does not excuse a different number.
    assert llm._checked_count(120, "37 poribar", "37 poribar") == (None, None)
    assert llm._checked_count(50, "ponchash poribar", "ponchash poribar") == (50, "ponchash poribar")
    assert llm.check_rank({"urgency": 80, "reason": "500 people are trapped."}, payload) is None
    assert llm.check_rank({"urgency": 80, "reason": "Eighty people are trapped."}, payload) is None
    assert llm.check_rank({"urgency": 180, "reason": "Trapped."}, payload) is None


def test_next_model_is_tried_then_rules_are_used(client, db_session, auth_headers_factory, inline, monkeypatch):
    tried = []

    def busy(model, kind, items):
        tried.append(model)
        raise httpx.ConnectError("busy")

    monkeypatch.setattr(llm, "_call", busy)
    monkeypatch.setattr(settings, "GEMINI_MODELS", "a, b")
    _report(db_session)
    body = client.get(
        "/api/v1/intelligence/dashboard?upazila=Senbagh", headers=auth_headers_factory("OPERATOR")
    ).json()["triage"]
    assert tried == ["a", "b"]
    assert body["ai"]["status"] == "unavailable"
    assert body["items"][0]["source"] == "RULES"
    assert db_session.query(LLMReading).count() == 0


def test_no_key_means_no_llm(db_session, monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(llm, "_start", lambda jobs: pytest.fail("called without a key"))
    assert llm.lookup(db_session, [_report(db_session)], "rank")["status"] == "off"


def test_local_gazetteer_fills_a_place_the_llm_does_not_know(db_session):
    reading = {"upazila": None, "district": None, "place_quote": None, "needs": [], "severity": "LOW",
               "households": None, "people": None, "count_quote": None, "trapped": False}
    local = {"division": "Chittagong", "district": "Feni", "upazila": "Sonagazi", "lat": 22.8, "lon": 91.4}
    assert llm.as_analysis(db_session, reading, local)["extracted"]["upazila"] == "Sonagazi"
    # A district the LLM did read is not overruled.
    other = llm.as_analysis(db_session, {**reading, "district": "Sylhet"}, local)["extracted"]
    assert (other["district"], other["upazila"]) == ("Sylhet", None)


def test_saved_details_not_in_the_message_are_kept_out_of_the_ranking(
    client, db_session, auth_headers_factory, inline, monkeypatch
):
    """The record says 10 households and Food; the message says only that water is rising."""
    headers = auth_headers_factory("OPERATOR")
    report = _report(db_session, message="Chhagalnaiya te pani barche", need_type="Food",
                     households_affected=10, people_affected=40, is_trapped=True)
    llm.lookup(db_session, [report], "rank")
    ranked = next(items for kind, items in inline if kind == "rank")
    assert ranked == [{"id": 0, "message": "Chhagalnaiya te pani barche", "confirmed_by_staff": {}}]

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")  # formula and rules from here on
    path = "/api/v1/intelligence/dashboard?upazila=Senbagh"
    body = client.get(path, headers=headers).json()
    item = body["triage"]["items"][0]
    assert item["unconfirmed"] == ["10 households, 40 people", "needs Food", "people trapped"]
    assert body["forecast"]["rows"][0]["unconfirmed_households"] == 10

    # Once staff confirm the headcount it counts, and is no longer flagged.
    client.patch(f"/api/v1/reports/{report.id}",
                 json={"households_affected": 10, "people_affected": 40}, headers=headers)
    after = client.get(path, headers=headers).json()
    assert after["triage"]["items"][0]["unconfirmed"] == ["needs Food", "people trapped"]
    assert after["triage"]["items"][0]["score"] > item["score"]
    assert after["forecast"]["rows"][0]["unconfirmed_households"] == 0


def test_verifying_a_report_does_not_confirm_its_details(client, db_session, auth_headers_factory):
    report = _report(db_session, households_affected=10)
    client.patch(f"/api/v1/reports/{report.id}", json={"status": "VERIFIED"}, headers=auth_headers_factory("OPERATOR"))
    assert report.confirmed_fields is None


def test_message_check_lists_reports_until_they_are_settled(client, db_session, auth_headers_factory):
    headers = auth_headers_factory("OPERATOR")
    path = "/api/v1/intelligence/dashboard?upazila=Senbagh"

    def review():
        return client.get(path, headers=headers).json()["review"]

    agrees = _report(db_session, 97001, "Senbagh e 10 poribar, khabar lagbe", need_type="Food",
                     households_affected=10, people_affected=40)
    differs = _report(db_session, 97002, "Senbagh e pani barche", need_type="Clean Water",
                      households_affected=10, people_affected=40)
    for report in (agrees, differs):
        report.severity = SeverityLevel.MODERATE
    db_session.flush()
    assert review() == {"count": 1, "items": [
        {"report_id": 97002, "issues": ["needs not in the message", "headcount not in the message"]},
    ]}
    # The table that opens uses the same comparison.
    body = client.get("/api/v1/intelligence/analyze/97002", headers=headers).json()
    assert list(body["issues"].values()) == review()["items"][0]["issues"]
    assert body["matches"] == {"location": True, "needs": False, "severity": True, "people": False}

    client.patch("/api/v1/reports/97002", json={"households_affected": 10, "people_affected": 40}, headers=headers)
    assert review()["items"][0]["issues"] == ["needs not in the message"]
    client.patch("/api/v1/reports/97002", json={"need_type": "Clean Water"}, headers=headers)
    assert review() == {"count": 0, "items": []}


def test_stated_but_unsaved_details_are_listed(client, db_session, auth_headers_factory):
    report = _report(db_session, message="Senbagh e 20 poribar, khabar lagbe", need_type="Medicine")
    report.severity = SeverityLevel.MODERATE
    db_session.flush()
    body = client.get(f"/api/v1/intelligence/analyze/{report.id}", headers=auth_headers_factory("OPERATOR")).json()
    assert body["issues"] == {
        "needs": "needs differ from the message", "people": "headcount in the message but not saved",
    }
