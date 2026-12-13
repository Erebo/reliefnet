"""
ReliefNet — MCP tool implementations.

Each function here is a thin adapter between an MCP tool call and the
real ReliefNet service layer.  The MCP server itself is only a transport;
all behaviour lives in this module so it can be unit-tested directly
without spawning a process or speaking JSON-RPC over stdio.

Every tool returns a plain dict that the server serialises into the MCP
``content`` payload.  Tools never raise: an error is reported as a
structured ``status: "ERROR"`` payload so an agent gets an actionable
message rather than a protocol-level crash.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _db():
    """Open a database session."""
    from backend.app.core.database import SessionLocal

    return SessionLocal()


def _error(message: str, **extra: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"status": "ERROR", "error": message}
    payload.update(extra)
    return payload


# ── get_flood_inundation_extents ───────────────────────────────────────────


def get_flood_inundation_extents(district: str) -> Dict[str, Any]:
    """
    Return the active flood simulation scenarios for a district.

    These are simulated scenarios seeded by the platform, not live
    satellite imagery, so the payload says so explicitly — an agent must
    not present them as observed flood extent.
    """
    from backend.app.models.flood import FloodSimulation

    db = _db()
    try:
        scenarios = (
            db.query(FloodSimulation)
            .filter(
                FloodSimulation.is_active.is_(True),
                FloodSimulation.affected_district.ilike(district),
            )
            .all()
        )

        if not scenarios:
            # Fall back to naming every active district so the agent knows
            # what *does* exist rather than only that this did not.
            available = sorted(
                {
                    s.affected_district
                    for s in db.query(FloodSimulation)
                    .filter(FloodSimulation.is_active.is_(True))
                    .all()
                    if s.affected_district
                }
            )
            return {
                "status": "NO_SCENARIO",
                "district": district,
                "message": f"No active flood scenario for '{district}'.",
                "available_districts": available,
                "scenarios": [],
            }

        payload = []
        for s in scenarios:
            try:
                upazilas = json.loads(s.affected_upazilas)
            except (TypeError, ValueError):
                upazilas = []
            try:
                polygon = json.loads(s.geojson_polygon)
            except (TypeError, ValueError):
                polygon = None

            payload.append(
                {
                    "scenario_id": s.id,
                    "name": s.name,
                    "severity": s.severity.value,
                    "district": s.affected_district,
                    "affected_upazilas": upazilas,
                    "water_level_m_est": s.water_level_m_est,
                    "source_label": s.source_label,
                    "simulated_at": (
                        s.simulated_at.isoformat() if s.simulated_at else None
                    ),
                    "geojson_polygon": polygon,
                }
            )

        return {
            "status": "SUCCESS",
            "district": district,
            "data_source": "ReliefNet flood simulation scenarios (SIMULATION, not live satellite imagery)",
            "scenario_count": len(payload),
            "scenarios": payload,
        }
    except Exception as exc:
        logger.exception("flood extents tool failed")
        return _error(f"Failed to read flood scenarios: {exc}", district=district)
    finally:
        db.close()


# ── search_nearby_shelters ─────────────────────────────────────────────────


def search_nearby_shelters(
    district: str,
    upazila: Optional[str] = None,
    limit: int = 20,
) -> Dict[str, Any]:
    """
    Return verified institutions usable as shelter or ground-truth anchors.

    Only institutions marked verified are returned: an unverified site is
    not a safe place to send people, and the whole point of this tool is
    to give an agent somewhere it can safely direct a convoy.
    """
    from backend.app.models.enums import VerificationStatus
    from backend.app.models.institution import Institution

    db = _db()
    try:
        query = db.query(Institution).filter(
            Institution.district.ilike(district),
            Institution.verification_status == VerificationStatus.VERIFIED,
        )
        if upazila:
            query = query.filter(Institution.upazila.ilike(upazila))

        institutions = query.order_by(Institution.name.asc()).limit(limit).all()

        shelters = []
        for inst in institutions:
            shelters.append(
                {
                    "institution_id": inst.id,
                    "name": inst.name,
                    "bangla_name": inst.bangla_name,
                    "type": inst.type.value,
                    "district": inst.district,
                    "upazila": inst.upazila,
                    "union": inst.union,
                    "latitude": inst.latitude,
                    "longitude": inst.longitude,
                    "capacity_est": inst.capacity_est,
                    "phone": inst.phone,
                    "source": inst.source,
                    "verification_status": inst.verification_status.value,
                    "last_verified_at": (
                        inst.last_verified_at.isoformat()
                        if inst.last_verified_at
                        else None
                    ),
                }
            )

        return {
            "status": "SUCCESS",
            "district": district,
            "upazila": upazila,
            "shelter_count": len(shelters),
            "shelters": shelters,
        }
    except Exception as exc:
        logger.exception("shelter search tool failed")
        return _error(
            f"Failed to search shelters: {exc}",
            district=district,
            upazila=upazila,
        )
    finally:
        db.close()


# ── check_relief_inventory ─────────────────────────────────────────────────


def check_relief_inventory(
    category: Optional[str] = None,
    upazila: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Return the double-entry relief inventory ledger.

    The ledger tracks available, reserved and delivered quantities
    separately.  The useful number to a dispatcher is the *free* stock —
    available minus reserved — because that is what can actually be
    promised to a sector right now.
    """
    from backend.app.models.enums import ResourceCategory
    from backend.app.models.provider import ReliefProvider

    db = _db()
    try:
        providers = (
            db.query(ReliefProvider)
            .filter(ReliefProvider.is_available.is_(True))
            .all()
        )

        totals: Dict[str, Dict[str, int]] = {}
        rows: List[Dict[str, Any]] = []

        for provider in providers:
            operating = []
            try:
                operating = json.loads(provider.operating_upazilas or "[]")
            except (TypeError, ValueError):
                operating = []

            if upazila and not any(
                upazila.lower() in str(op).lower() for op in operating
            ):
                continue

            for resource in provider.resources:
                if category and resource.category.value != category.upper():
                    continue

                free = resource.available_qty - resource.reserved_qty
                bucket = totals.setdefault(
                    resource.category.value,
                    {"available": 0, "reserved": 0, "delivered": 0, "free": 0},
                )
                bucket["available"] += resource.available_qty
                bucket["reserved"] += resource.reserved_qty
                bucket["delivered"] += resource.delivered_qty
                bucket["free"] += free

                rows.append(
                    {
                        "provider_id": provider.id,
                        "provider_name": provider.name,
                        "provider_type": provider.type.value,
                        "category": resource.category.value,
                        "item_name": resource.item_name,
                        "available_qty": resource.available_qty,
                        "reserved_qty": resource.reserved_qty,
                        "delivered_qty": resource.delivered_qty,
                        "free_qty": free,
                        "unit": resource.unit,
                        "operating_upazilas": operating,
                    }
                )

        rows.sort(key=lambda r: (r["category"], r["provider_name"]))

        return {
            "status": "SUCCESS",
            "category": category.upper() if category else None,
            "upazila": upazila,
            "provider_count": len({r["provider_id"] for r in rows}),
            "line_count": len(rows),
            "totals_by_category": totals,
            "inventory": rows,
        }
    except Exception as exc:
        logger.exception("inventory tool failed")
        return _error(
            f"Failed to read relief inventory: {exc}",
            category=category,
            upazila=upazila,
        )
    finally:
        db.close()


# ── detect_spatial_gaps ────────────────────────────────────────────────────


def detect_spatial_gaps(district: Optional[str] = None) -> Dict[str, Any]:
    """
    Run the real operational gap engine and return its alerts.

    The engine scans report tallies, verifications, assignments and
    deliveries.  When a district is given, alerts are narrowed to that
    district and the total count reflects the filtered set — otherwise an
    agent would read a district-scoped answer as the global picture.
    """
    from backend.app.services.gap_service import detect_operational_gaps

    db = _db()
    try:
        gaps = detect_operational_gaps(db)

        if district:
            gaps = [
                g
                for g in gaps
                if (g.district or "").lower() == district.lower()
            ]

        alerts = []
        for g in gaps:
            alerts.append(
                {
                    "id": g.id,
                    "gap_type": g.gap_type.value,
                    "severity": g.severity.value,
                    "title": g.title,
                    "district": g.district,
                    "upazila": g.upazila,
                    "report_count": g.report_count,
                    "verified_households_affected": g.verified_households_affected,
                    "assigned_providers_count": g.assigned_providers_count,
                    "delivered_food_packages": g.delivered_food_packages,
                    "description": g.description,
                    "recommended_action": g.recommended_action,
                    "action_type": g.action_type,
                }
            )

        return {
            "status": "SUCCESS",
            "district": district,
            "scoped": district is not None,
            "gap_count": len(alerts),
            "critical_gap_count": sum(
                1 for a in alerts if a["gap_type"] == "CRITICAL_GAP"
            ),
            "duplication_alert_count": sum(
                1 for a in alerts if a["gap_type"] == "AID_DUPLICATION"
            ),
            "gaps": alerts,
        }
    except Exception as exc:
        logger.exception("gap detection tool failed")
        return _error(f"Failed to run gap detection: {exc}", district=district)
    finally:
        db.close()


# ── parse_distress_sms ─────────────────────────────────────────────────────


def parse_distress_sms(
    sms_body: str,
    sender: str = "+8800000000000",
) -> Dict[str, Any]:
    """
    Parse a distress SMS through the real NLU engine.

    Uses the model-primary parser with its regex fallback, so the output
    matches what the platform's own SMS ingestion pipeline produces.  The
    ``parser`` field reports which path was taken, because a regex-derived
    location is far less reliable than a model-derived one and an agent
    should weigh the two differently.
    """
    try:
        from backend.app.nlp.inference import get_engine
        from backend.app.nlp.inference import parse_sms_report

        engine = get_engine()
        model_available = engine.available
        model_reason = engine.unavailable_reason

        result = parse_sms_report(sender, sms_body)

        payload: Dict[str, Any] = {
            "status": "SUCCESS",
            "sms_body": sms_body,
            "parser": "model+regex union" if model_available else "regex fallback",
            "model_available": model_available,
            "location": result.get("location"),
            "division": result.get("division"),
            "district": result.get("district"),
            "upazila": result.get("upazila"),
            "union": result.get("union"),
            "lat": result.get("lat"),
            "lon": result.get("lon"),
            "location_confidence": result.get("location_confidence"),
            "need_types": result.get("need_types") or [],
            "severity": result.get("severity"),
            "households_affected": result.get("households_affected"),
            "people_affected": result.get("people_affected"),
            "is_urgent": result.get("is_urgent"),
            "is_trapped": result.get("is_trapped"),
        }

        if not model_available and model_reason:
            payload["model_note"] = model_reason

        # A parse with no location is not actionable for a convoy, so the
        # agent should be told plainly rather than left to infer it.
        if not result.get("location"):
            payload["warning"] = (
                "No location was resolved from this message; it cannot be "
                "routed to a sector without ground-truthing."
            )

        return payload
    except Exception as exc:
        logger.exception("SMS parsing tool failed")
        return _error(f"Failed to parse SMS: {exc}", sms_body=sms_body)


# ── Tool registry ──────────────────────────────────────────────────────────


TOOL_HANDLERS = {
    "get_flood_inundation_extents": get_flood_inundation_extents,
    "search_nearby_shelters": search_nearby_shelters,
    "check_relief_inventory": check_relief_inventory,
    "detect_spatial_gaps": detect_spatial_gaps,
    "parse_distress_sms": parse_distress_sms,
}


def call_tool(name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Dispatch a tool call to its implementation.

    Unknown tools and bad arguments produce a structured error payload
    rather than an exception, so a misbehaving agent gets a response it
    can read instead of a dead connection.
    """
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return _error(
            f"Unknown tool: {name}",
            available_tools=sorted(TOOL_HANDLERS.keys()),
        )

    args = arguments or {}
    try:
        return handler(**args)
    except TypeError as exc:
        return _error(
            f"Invalid arguments for '{name}': {exc}",
            expected_arguments=list(_accepted_args(handler)),
        )
    except Exception as exc:
        logger.exception("tool '%s' failed", name)
        return _error(f"Tool '{name}' failed: {exc}")


def _accepted_args(handler) -> List[str]:
    """Best-effort list of the keyword arguments a handler accepts."""
    import inspect

    try:
        return list(inspect.signature(handler).parameters.keys())
    except (TypeError, ValueError):  # pragma: no cover - defensive
        return []
