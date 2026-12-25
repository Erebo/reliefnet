"""Tests for the product-intelligence layer: triage, recommendations,
duplicate detection and demand-vs-capacity forecasting.

These cover both the pure scoring logic (so a weight change that inverts
the ranking fails loudly) and the HTTP surface the dashboard reads from.
"""

from datetime import datetime, timedelta, timezone

import pytest

from backend.app.models.enums import (
    ReportSource,
    ReportStatus,
    ResourceCategory,
    SeverityLevel,
)
from backend.app.models.report import CommunityReport
from backend.app.services.duplicate_service import (
    DUPLICATE_THRESHOLD,
    cluster_duplicates,
    compare_reports,
    find_duplicates,
    haversine_meters,
    jaccard,
    tokenize,
)
from backend.app.services.forecast_service import forecast_by_upazila, forecast_summary
from backend.app.services.recommendation_service import (
    coverage_summary,
    recommend_providers,
    sector_requirements,
)
from backend.app.services.triage_service import score_report, triage_pending_reports


# ── Fixtures ────────────────────────────────────────────────────────────────


def _make_report(
    db,
    *,
    report_id,
    upazila="Sonagazi",
    district="Feni",
    union_name=None,
    locality=None,
    lat=None,
    lon=None,
    message="Water is rising, families need help",
    severity=SeverityLevel.MODERATE,
    people=0,
    households=0,
    trapped=False,
    needs=None,
    status=ReportStatus.UNVERIFIED,
    created_at=None,
):
    """Insert a community report directly, bypassing the API."""
    report = CommunityReport(
        id=report_id,
        source=ReportSource.SMS,
        raw_message=message,
        district=district,
        upazila=upazila,
        union=union_name,
        locality_details=locality,
        latitude=lat,
        longitude=lon,
        severity=severity,
        people_affected=people,
        households_affected=households,
        is_trapped=trapped,
        need_type=needs,
        status=status,
        location_confidence="MEDIUM",
        created_at=created_at or datetime.now(timezone.utc),
    )
    db.add(report)
    db.flush()
    return report


# ── Triage scoring ──────────────────────────────────────────────────────────


def test_trivial_report_scores_low(db_session):
    """A small, unremarkable report must not reach dispatch priority."""
    report = _make_report(
        db_session,
        report_id=90001,
        message="Minor waterlogging on the road",
        severity=SeverityLevel.LOW,
        people=2,
        households=1,
        needs="Food",
    )
    score = score_report(report)

    assert score.priority.value == "LOW"
    assert score.score < 25
    assert score.signals, "a score must carry its contributing signals"


def test_trapped_critical_report_scores_critical(db_session):
    """A trapped, critical, life-safety report must escalate."""
    report = _make_report(
        db_session,
        report_id=90002,
        message="Families trapped on a rooftop, need a rescue boat",
        severity=SeverityLevel.CRITICAL,
        people=120,
        households=30,
        trapped=True,
        needs="Boat Rescue",
    )
    score = score_report(report)

    assert score.priority.value == "CRITICAL"
    assert score.score >= 70

    labels = {s.label for s in score.signals}
    assert "Trapped" in labels
    assert "Needs" in labels

    trapped_signal = next(s for s in score.signals if s.label == "Trapped")
    assert trapped_signal.points > 0


def test_more_people_raises_the_score(db_session):
    """Score must rise with the number of people affected."""
    small = _make_report(
        db_session, report_id=90003, message="Need help", people=5, households=1
    )
    large = _make_report(
        db_session, report_id=90004, message="Need help", people=150, households=30
    )

    assert score_report(large).score > score_report(small).score


def test_resolved_report_is_damped(db_session):
    """A report already being handled must not compete for a dispatch."""
    open_report = _make_report(
        db_session,
        report_id=90005,
        message="Trapped families need boat rescue",
        severity=SeverityLevel.CRITICAL,
        people=100,
        households=25,
        trapped=True,
        needs="Boat Rescue",
        status=ReportStatus.UNVERIFIED,
    )
    resolved = _make_report(
        db_session,
        report_id=90006,
        message="Trapped families need boat rescue",
        severity=SeverityLevel.CRITICAL,
        people=100,
        households=25,
        trapped=True,
        needs="Boat Rescue",
        status=ReportStatus.RESOLVED,
    )

    assert score_report(resolved).score < score_report(open_report).score


def test_triage_queue_excludes_assigned_reports(db_session):
    """Reports already linked to a dispatch must leave the queue."""
    assigned = _make_report(
        db_session,
        report_id=90007,
        message="Need food",
        severity=SeverityLevel.HIGH,
        people=40,
        households=10,
    )
    assigned.assignment_id = 1
    db_session.flush()

    queued = _make_report(
        db_session,
        report_id=90008,
        message="Need food",
        severity=SeverityLevel.HIGH,
        people=40,
        households=10,
    )

    ids = [s.report_id for s in triage_pending_reports(db_session, limit=100)]
    assert queued.id in ids
    assert assigned.id not in ids


# ── Duplicate detection ─────────────────────────────────────────────────────


def test_haversine_is_accurate():
    """One degree of latitude is roughly 111 km."""
    distance = haversine_meters(0.0, 0.0, 1.0, 0.0)
    assert 110_000 < distance < 112_000

    assert haversine_meters(22.85, 91.39, 22.85, 91.39) == pytest.approx(0.0)


def test_tokenize_drops_stopwords():
    """Stopwords must not inflate a similarity score."""
    tokens = tokenize("We need water in the flooded area please")
    assert "the" not in tokens
    assert "we" not in tokens
    assert "please" not in tokens
    # "water" and "flooded" are themselves stopwords in the domain list, so
    # only the informative token survives.
    assert "area" in tokens


def test_jaccard_bounds():
    assert jaccard(set(), set()) == 0.0
    assert jaccard({"a"}, set()) == 0.0
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0
    assert 0.0 < jaccard({"a", "b"}, {"a", "c"}) < 1.0


def test_true_duplicate_is_flagged(db_session):
    """Two reports of the same incident must be flagged as duplicates."""
    base = datetime(2026, 12, 13, 10, 0, 0)
    a = _make_report(
        db_session,
        report_id=90011,
        message="Water rising in Char Chandia, 30 families need rescue boat",
        severity=SeverityLevel.CRITICAL,
        people=120,
        households=30,
        trapped=True,
        needs="Boat Rescue",
        union_name="Char Chandia",
        locality="Char Chandia",
        lat=22.8430,
        lon=91.3850,
        created_at=base,
    )
    b = _make_report(
        db_session,
        report_id=90012,
        message="Water rising in Char Chandia, 30 families need rescue boat urgently",
        severity=SeverityLevel.CRITICAL,
        people=120,
        households=30,
        trapped=True,
        needs="Boat Rescue",
        union_name="Char Chandia",
        locality="Char Chandia",
        lat=22.8431,
        lon=91.3851,
        created_at=base + timedelta(minutes=5),
    )

    pair = compare_reports(a, b)
    assert pair.is_duplicate
    assert pair.score >= DUPLICATE_THRESHOLD
    assert pair.distance_meters is not None
    assert pair.distance_meters < 50
    assert "rescue" in pair.shared_terms or "chandia" in pair.shared_terms


def test_distant_reports_are_not_duplicates(db_session):
    """Two unrelated reports far apart must not be flagged."""
    base = datetime(2026, 12, 13, 10, 0, 0)
    a = _make_report(
        db_session,
        report_id=90013,
        upazila="Sonagazi",
        message="Need drinking water in Sonagazi market",
        severity=SeverityLevel.MODERATE,
        people=10,
        households=3,
        lat=22.8500,
        lon=91.3900,
        created_at=base,
    )
    b = _make_report(
        db_session,
        report_id=90014,
        upazila="Parshuram",
        message="Bridge collapsed near the river, stranded people",
        severity=SeverityLevel.CRITICAL,
        people=50,
        households=12,
        lat=23.2140,
        lon=91.4390,
        created_at=base,
    )

    pair = compare_reports(a, b)
    assert not pair.is_duplicate
    assert all(p.report_a_id not in (a.id, b.id) or p.report_b_id not in (a.id, b.id) for p in find_duplicates(db_session))


def test_cluster_identical_sonagazi_messages_without_deleting(db_session):
    """Three identical Sonagazi reports group into one cluster without deleting or merging rows."""
    base = datetime(2026, 12, 25, 11, 0, 0, tzinfo=timezone.utc)
    msg = "Sonagazi Sadar e pani 4 feet uthse. 12 poribar panibondi, boat rescue o dry food dorkar."
    r1 = _make_report(
        db_session,
        report_id=90017,
        upazila="Sonagazi",
        message=msg,
        severity=SeverityLevel.CRITICAL,
        people=48,
        households=12,
        needs="Boat Rescue, Food",
        status=ReportStatus.VERIFIED,
        lat=22.8500,
        lon=91.3900,
        created_at=base,
    )
    r2 = _make_report(
        db_session,
        report_id=90018,
        upazila="Sonagazi",
        message=msg,
        severity=SeverityLevel.CRITICAL,
        people=48,
        households=12,
        needs="Boat Rescue, Food",
        status=ReportStatus.UNVERIFIED,
        lat=22.8500,
        lon=91.3900,
        created_at=base + timedelta(hours=3),
    )
    r3 = _make_report(
        db_session,
        report_id=90019,
        upazila="Sonagazi",
        message=msg,
        severity=SeverityLevel.CRITICAL,
        people=48,
        households=12,
        needs="Boat Rescue, Food",
        status=ReportStatus.UNVERIFIED,
        lat=22.8500,
        lon=91.3900,
        created_at=base + timedelta(hours=3, minutes=5),
    )
    db_session.flush()

    clusters = cluster_duplicates(db_session, upazila="Sonagazi")
    target = next((c for c in clusters if {r1.id, r2.id, r3.id}.issubset(set(c.report_ids))), None)
    assert target is not None, f"Expected all 3 identical reports to cluster, got {clusters}"
    assert set(target.report_ids) == {r1.id, r2.id, r3.id}

    # Reports must never be deleted or merged automatically.
    remaining = (
        db_session.query(CommunityReport)
        .filter(CommunityReport.id.in_([r1.id, r2.id, r3.id]))
        .count()
    )
    assert remaining == 3


def test_cluster_identical_sms_without_coordinates(db_session):
    """Three identical SMS messages from the same upazila group even without GPS coordinates."""
    base = datetime(2026, 12, 25, 14, 0, 0, tzinfo=timezone.utc)
    msg = "Sonagazi Sadar e pani 4 feet uthse. 12 poribar panibondi, boat rescue o dry food dorkar."
    ids = [90111, 90112, 90113]
    for idx, rid in enumerate(ids):
        _make_report(
            db_session,
            report_id=rid,
            upazila="Sonagazi",
            message=msg,
            severity=SeverityLevel.CRITICAL,
            lat=None,
            lon=None,
            created_at=base + timedelta(minutes=idx * 5),
        )
    db_session.flush()

    clusters = cluster_duplicates(db_session, upazila="Sonagazi")
    target = next((c for c in clusters if set(ids).issubset(set(c.report_ids))), None)
    assert target is not None, f"Expected coordinate-less duplicates to cluster, got {clusters}"
    assert (
        db_session.query(CommunityReport).filter(CommunityReport.id.in_(ids)).count()
        == 3
    )
    assert pair.score < DUPLICATE_THRESHOLD


def test_stale_report_is_not_a_duplicate(db_session):
    """A much later report about the same place is an escalation, not a repeat."""
    base = datetime(2026, 12, 13, 10, 0, 0)
    a = _make_report(
        db_session,
        report_id=90015,
        message="Water rising, need rescue boat in Sonagazi",
        severity=SeverityLevel.CRITICAL,
        lat=22.8500,
        lon=91.3900,
        created_at=base,
    )
    b = _make_report(
        db_session,
        report_id=90016,
        message="Water rising, need rescue boat in Sonagazi",
        severity=SeverityLevel.CRITICAL,
        lat=22.8500,
        lon=91.3900,
        created_at=base + timedelta(days=30),
    )

    pair = compare_reports(a, b)
    assert not pair.is_duplicate
    assert all(p.report_a_id not in (a.id, b.id) or p.report_b_id not in (a.id, b.id) for p in find_duplicates(db_session))


def test_cluster_identical_sonagazi_messages_without_deleting(db_session):
    """Three identical Sonagazi reports group into one cluster without deleting or merging rows."""
    base = datetime(2026, 12, 25, 11, 0, 0, tzinfo=timezone.utc)
    msg = "Sonagazi Sadar e pani 4 feet uthse. 12 poribar panibondi, boat rescue o dry food dorkar."
    r1 = _make_report(
        db_session,
        report_id=90017,
        upazila="Sonagazi",
        message=msg,
        severity=SeverityLevel.CRITICAL,
        people=48,
        households=12,
        needs="Boat Rescue, Food",
        status=ReportStatus.VERIFIED,
        lat=22.8500,
        lon=91.3900,
        created_at=base,
    )
    r2 = _make_report(
        db_session,
        report_id=90018,
        upazila="Sonagazi",
        message=msg,
        severity=SeverityLevel.CRITICAL,
        people=48,
        households=12,
        needs="Boat Rescue, Food",
        status=ReportStatus.UNVERIFIED,
        lat=22.8500,
        lon=91.3900,
        created_at=base + timedelta(hours=3),
    )
    r3 = _make_report(
        db_session,
        report_id=90019,
        upazila="Sonagazi",
        message=msg,
        severity=SeverityLevel.CRITICAL,
        people=48,
        households=12,
        needs="Boat Rescue, Food",
        status=ReportStatus.UNVERIFIED,
        lat=22.8500,
        lon=91.3900,
        created_at=base + timedelta(hours=3, minutes=5),
    )
    db_session.flush()

    clusters = cluster_duplicates(db_session, upazila="Sonagazi")
    target = next((c for c in clusters if {r1.id, r2.id, r3.id}.issubset(set(c.report_ids))), None)
    assert target is not None, f"Expected all 3 identical reports to cluster, got {clusters}"
    assert set(target.report_ids) == {r1.id, r2.id, r3.id}

    # Reports must never be deleted or merged automatically.
    remaining = (
        db_session.query(CommunityReport)
        .filter(CommunityReport.id.in_([r1.id, r2.id, r3.id]))
        .count()
    )
    assert remaining == 3


def test_cluster_identical_sms_without_coordinates(db_session):
    """Three identical SMS messages from the same upazila group even without GPS coordinates."""
    base = datetime(2026, 12, 25, 14, 0, 0, tzinfo=timezone.utc)
    msg = "Sonagazi Sadar e pani 4 feet uthse. 12 poribar panibondi, boat rescue o dry food dorkar."
    ids = [90111, 90112, 90113]
    for idx, rid in enumerate(ids):
        _make_report(
            db_session,
            report_id=rid,
            upazila="Sonagazi",
            message=msg,
            severity=SeverityLevel.CRITICAL,
            lat=None,
            lon=None,
            created_at=base + timedelta(minutes=idx * 5),
        )
    db_session.flush()

    clusters = cluster_duplicates(db_session, upazila="Sonagazi")
    target = next((c for c in clusters if set(ids).issubset(set(c.report_ids))), None)
    assert target is not None, f"Expected coordinate-less duplicates to cluster, got {clusters}"
    assert (
        db_session.query(CommunityReport).filter(CommunityReport.id.in_(ids)).count()
        == 3
    )


# ── Recommendations ────────────────────────────────────────────────────────


def test_sector_requirements_count_only_open_reports(db_session):
    """A report already assigned must not keep counting towards need."""
    open_report = _make_report(
        db_session,
        report_id=90021,
        upazila="Darpanagar",
        households=20,
        needs="Food",
    )
    assigned = _make_report(
        db_session,
        report_id=90022,
        upazila="Darpanagar",
        households=30,
        needs="Food",
    )
    assigned.assignment_id = 1
    db_session.flush()

    requirements = sector_requirements(db_session, "Darpanagar")
    assert len(requirements) == 1
    assert requirements[0].category == ResourceCategory.FOOD
    assert requirements[0].households == 20


def test_recommendations_respect_reserved_stock(db_session):
    """Reserved stock must not be offered to a second sector."""
    from backend.app.models.provider import ReliefProvider, ReliefResource
    from backend.app.models.enums import ProviderType

    provider = ReliefProvider(
        id=90101,
        name="Reserve Test NGO",
        type=ProviderType.LOCAL_NGO,
        contact_person="Lead",
        phone="+8801700000000",
        operating_upazilas='["Darpanagar"]',
        is_verified=True,
        is_available=True,
    )
    db_session.add(provider)
    db_session.add(
        ReliefResource(
            id=90102,
            provider_id=90101,
            category=ResourceCategory.FOOD,
            item_name="Food Packs",
            available_qty=100,
            reserved_qty=90,
            delivered_qty=0,
            unit="packages",
        )
    )
    db_session.flush()

    _make_report(
        db_session,
        report_id=90023,
        upazila="Darpanagar",
        households=40,
        needs="Food",
    )

    # Only 10 units are genuinely free.
    coverage = coverage_summary(db_session, "Darpanagar")
    assert coverage["total_available"] == 10
    assert coverage["fully_covered"] is False

    matches = recommend_providers(db_session, "Darpanagar")
    food_match = next(
        m for m in matches if ResourceCategory.FOOD.value in m.matched_categories
    )
    assert food_match.shortfall.get("FOOD", 0) > 0


def test_provider_in_operating_area_outranks_outsider(db_session):
    """A local provider must be preferred over an equally stocked outsider."""
    from backend.app.models.provider import ReliefProvider, ReliefResource
    from backend.app.models.enums import ProviderType

    local = ReliefProvider(
        id=90201,
        name="Local NGO",
        type=ProviderType.LOCAL_NGO,
        contact_person="Lead",
        phone="+8801700000001",
        operating_upazilas='["Darpanagar"]',
        is_verified=True,
        is_available=True,
    )
    outsider = ReliefProvider(
        id=90202,
        name="Distant NGO",
        type=ProviderType.LOCAL_NGO,
        contact_person="Lead",
        phone="+8801700000002",
        operating_upazilas='["Parshuram"]',
        is_verified=True,
        is_available=True,
    )
    db_session.add_all([local, outsider])
    db_session.add_all(
        [
            ReliefResource(
                id=90203,
                provider_id=90201,
                category=ResourceCategory.FOOD,
                item_name="Food Packs",
                available_qty=100,
                reserved_qty=0,
                delivered_qty=0,
                unit="packages",
            ),
            ReliefResource(
                id=90204,
                provider_id=90202,
                category=ResourceCategory.FOOD,
                item_name="Food Packs",
                available_qty=100,
                reserved_qty=0,
                delivered_qty=0,
                unit="packages",
            ),
        ]
    )
    db_session.flush()

    _make_report(
        db_session,
        report_id=90024,
        upazila="Darpanagar",
        households=40,
        needs="Food",
    )

    matches = recommend_providers(db_session, "Darpanagar")
    assert matches, "expected at least one provider recommendation"
    assert matches[0].provider_name == "Local NGO"
    assert matches[0].in_operating_area


def test_unverified_provider_is_not_recommended(db_session):
    """Only verified, available providers may be recommended."""
    from backend.app.models.provider import ReliefProvider, ReliefResource
    from backend.app.models.enums import ProviderType

    unverified = ReliefProvider(
        id=90301,
        name="Unverified NGO",
        type=ProviderType.LOCAL_NGO,
        contact_person="Lead",
        phone="+8801700000003",
        operating_upazilas='["Darpanagar"]',
        is_verified=False,
        is_available=True,
    )
    db_session.add(unverified)
    db_session.add(
        ReliefResource(
            id=90302,
            provider_id=90301,
            category=ResourceCategory.FOOD,
            item_name="Food Packs",
            available_qty=500,
            reserved_qty=0,
            delivered_qty=0,
            unit="packages",
        )
    )
    db_session.flush()

    _make_report(
        db_session,
        report_id=90025,
        upazila="Darpanagar",
        households=40,
        needs="Food",
    )

    matches = recommend_providers(db_session, "Darpanagar")
    assert all(m.provider_name != "Unverified NGO" for m in matches)


# ── Forecasting ────────────────────────────────────────────────────────────


def test_forecast_flags_a_sector_in_shortfall(db_session):
    """A sector needing more than the fleet holds must show a shortfall."""
    from backend.app.models.provider import ReliefProvider, ReliefResource
    from backend.app.models.enums import ProviderType

    provider = ReliefProvider(
        id=90401,
        name="Small NGO",
        type=ProviderType.LOCAL_NGO,
        contact_person="Lead",
        phone="+8801700000004",
        operating_upazilas='["Kalmakanda"]',
        is_verified=True,
        is_available=True,
    )
    db_session.add(provider)
    db_session.add(
        ReliefResource(
            id=90402,
            provider_id=90401,
            category=ResourceCategory.FOOD,
            item_name="Food Packs",
            available_qty=5,
            reserved_qty=0,
            delivered_qty=0,
            unit="packages",
        )
    )
    db_session.flush()

    _make_report(
        db_session,
        report_id=90031,
        upazila="Kalmakanda",
        households=100,
        people=400,
        needs="Food",
    )

    rows = forecast_by_upazila(db_session)
    row = next(r for r in rows if r.upazila == "Kalmakanda")
    assert row.projected_shortfall > 0
    assert row.trend == "SHORTFALL"
    assert row.coverage_ratio < 1.0

    summary = forecast_summary(db_session)
    assert summary["sectors_in_shortfall"] >= 1
    assert summary["total_shortfall"] > 0


def test_forecast_reports_need_categories(db_session):
    """Each sector row must break down its requirement by category."""
    _make_report(
        db_session,
        report_id=90032,
        upazila="Nagarkanda",
        households=10,
        people=40,
        needs="Food, Medicine",
    )

    rows = forecast_by_upazila(db_session)
    row = next(r for r in rows if r.upazila == "Nagarkanda")
    categories = {b["category"] for b in row.category_breakdown}
    assert "FOOD" in categories
    assert "MEDICINE" in categories


def test_forecast_scopes_capacity_to_operating_upazila_and_sums_delivered_units(db_session):
    """
    Stock held by a provider that does not operate in Fulgazi must not mark
    Fulgazi as 100% covered, people-only counts convert cleanly to households,
    and delivered_quantity sums delivered item units rather than convoy count.
    """
    from datetime import datetime, timezone
    from backend.app.models.assignment import ReliefAssignment
    from backend.app.models.delivery import DeliveryItem, ReliefDelivery
    from backend.app.models.enums import AssignmentStatus, ProviderType
    from backend.app.models.provider import ReliefProvider, ReliefResource

    local_provider = ReliefProvider(
        id=90411,
        name="Fulgazi Food Provider",
        type=ProviderType.LOCAL_NGO,
        contact_person="Lead A",
        phone="+8801700000011",
        operating_upazilas='["Fulgazi"]',
        is_verified=True,
        is_available=True,
    )
    remote_provider = ReliefProvider(
        id=90412,
        name="Remote Water Provider",
        type=ProviderType.LOCAL_NGO,
        contact_person="Lead B",
        phone="+8801700000012",
        operating_upazilas='["Sonagazi"]',
        is_verified=True,
        is_available=True,
    )
    db_session.add_all([local_provider, remote_provider])
    db_session.add_all(
        [
            ReliefResource(
                id=90413,
                provider_id=90411,
                category=ResourceCategory.FOOD,
                item_name="Food Packs",
                available_qty=100,
                reserved_qty=0,
                delivered_qty=0,
                unit="packages",
            ),
            ReliefResource(
                id=90414,
                provider_id=90412,
                category=ResourceCategory.WATER,
                item_name="Water",
                available_qty=4000,
                reserved_qty=0,
                delivered_qty=0,
                unit="liters",
            ),
        ]
    )
    # People-only report (60 people -> 15 households -> 15 Food + 45 Water = 60 units)
    _make_report(
        db_session,
        report_id=90033,
        upazila="Fulgazi",
        households=0,
        people=60,
        needs="Food, Drinking Water",
    )

    asg = ReliefAssignment(
        id=90415,
        provider_id=90411,
        destination_division="Chittagong",
        destination_district="Feni",
        destination_upazila="Fulgazi",
        allocated_resources='[{"category": "FOOD", "quantity": 10}]',
        status=AssignmentStatus.DELIVERED,
        delivered_at=datetime.now(timezone.utc),
    )
    db_session.add(asg)
    db_session.flush()
    delivery = ReliefDelivery(
        id=90416,
        assignment_id=90415,
        status=AssignmentStatus.DELIVERED,
        people_served=40,
        households_served=10,
    )
    db_session.add(delivery)
    db_session.flush()
    db_session.add(
        DeliveryItem(
            id=90417,
            delivery_id=90416,
            resource_category=ResourceCategory.FOOD,
            item_name="Food Packs",
            quantity_delivered=10,
            unit="packages",
        )
    )
    db_session.flush()

    rows = forecast_by_upazila(db_session, upazila="Fulgazi")
    row = next(r for r in rows if r.upazila == "Fulgazi")
    assert row.required_quantity == 60
    assert row.available_capacity == 15
    assert row.projected_shortfall == 45
    assert row.outstanding_quantity == 60
    assert row.delivered_quantity == 10
    assert row.coverage_ratio == 0.25
    assert row.trend == "SHORTFALL"


# ── HTTP surface ───────────────────────────────────────────────────────────


def test_intelligence_triage_endpoint(client, auth_headers_factory):
    headers = auth_headers_factory("ADMIN", email="intel_admin@reliefnet.bd")
    res = client.get("/api/v1/intelligence/triage", headers=headers)

    assert res.status_code == 200, res.text
    body = res.json()
    assert "queue_length" in body
    assert "items" in body

    for item in body["items"]:
        assert 0 <= item["score"] <= 100
        assert item["priority"] in {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
        assert item["rationale"]
        assert item["signals"]


def test_intelligence_forecast_endpoint(client, auth_headers_factory):
    headers = auth_headers_factory("ADMIN", email="intel_admin@reliefnet.bd")
    res = client.get("/api/v1/intelligence/forecast", headers=headers)

    assert res.status_code == 200, res.text
    body = res.json()
    for key in (
        "sectors_analysed",
        "total_required",
        "total_available",
        "total_shortfall",
        "rows",
    ):
        assert key in body


def test_intelligence_duplicates_endpoint(client, auth_headers_factory):
    headers = auth_headers_factory("ADMIN", email="intel_admin@reliefnet.bd")
    res = client.get("/api/v1/intelligence/duplicates", headers=headers)

    assert res.status_code == 200, res.text
    body = res.json()
    assert "pairs" in body
    assert "clusters" in body
    assert "threshold" in body

    for pair in body["pairs"]:
        assert 0.0 <= pair["score"] <= 1.0
        assert pair["report_a_id"] != pair["report_b_id"]
        assert pair["reason"]


def test_intelligence_recommendations_endpoint(client, auth_headers_factory):
    headers = auth_headers_factory("ADMIN", email="intel_admin@reliefnet.bd")
    res = client.get(
        "/api/v1/intelligence/recommendations?upazila=Sonagazi", headers=headers
    )

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["upazila"] == "Sonagazi"
    assert "requirements" in body
    assert "providers" in body
    assert "coverage" in body


def test_intelligence_dashboard_endpoint(client, auth_headers_factory):
    """The dashboard payload must carry every section the UI renders."""
    headers = auth_headers_factory("ADMIN", email="intel_admin@reliefnet.bd")
    res = client.get("/api/v1/intelligence/dashboard", headers=headers)

    assert res.status_code == 200, res.text
    body = res.json()
    for key in ("triage", "duplicates", "forecast", "recommendations", "gaps"):
        assert key in body, f"dashboard payload missing {key}"

    assert "queue_length" in body["triage"]
    assert "rows" in body["forecast"]
    assert isinstance(body["gaps"], list)


def test_intelligence_endpoints_require_auth(client):
    """All /intelligence routes must reject unauthenticated requests."""
    for path in (
        "/api/v1/intelligence/triage",
        "/api/v1/intelligence/recommendations?upazila=Sonagazi",
        "/api/v1/intelligence/duplicates",
        "/api/v1/intelligence/forecast",
        "/api/v1/intelligence/dashboard",
    ):
        res = client.get(path)
        assert res.status_code == 401, f"{path} returned {res.status_code}"
