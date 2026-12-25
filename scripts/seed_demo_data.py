import sys
import os
import json
import sqlite3
from datetime import datetime, timezone, timedelta

# Add root directory to sys.path
sys.path.insert(0, os.path.abspath("."))

from backend.app.core.config import settings
from backend.app.core.database import SessionLocal, upgrade_schema
from backend.app.core.security import get_password_hash
from backend.app.models import (
    User, UserRole, AdministrativeArea, Institution,
    ReliefProvider, ReliefResource, CommunityReport,
    VerificationRecord, ReliefAssignment, ReliefDelivery,
    DeliveryItem, SMSMessage, Communication, AuditLog, FloodSimulation,
    ReportSource, ReportStatus, SeverityLevel,
    VerificationCondition, VerificationStatus,
    ProviderType, ResourceCategory, AssignmentStatus, AssignmentPriority
)
from scripts import demo_scenario
from backend.app.geo.boundary_loader import seed_geographic_data_if_empty

def seed_scenario(db):
    """Providers, reports, convoys and deliveries from scripts/demo_scenario.py, in one transaction."""
    now = datetime.now(timezone.utc)

    def ago(hours):
        return now - timedelta(hours=hours)

    staff = {u.role: u for u in db.query(User).order_by(User.id.desc()).all()}
    operator, verifier = staff[UserRole.OPERATOR], staff[UserRole.VERIFIER]

    providers = []
    for name, bangla, kind, contact, phone, address, upazilas, stock in demo_scenario.PROVIDERS:
        provider = ReliefProvider(
            name=name, bangla_name=bangla, type=ProviderType(kind), contact_person=contact, phone=phone,
            address=address, operating_upazilas=json.dumps(upazilas),
            is_available=True, is_verified=True, is_demo_data=True, created_at=ago(240), updated_at=ago(240),
        )
        provider.resources = [
            ReliefResource(category=ResourceCategory(category), item_name=item, available_qty=total,
                           reserved_qty=0, delivered_qty=0, unit=unit, last_updated=ago(240))
            for category, item, total, unit in stock
        ]
        providers.append(provider)
    db.add_all(providers)
    db.flush()

    # Convoys take their stock from the provider's lines, so every total adds up.
    convoys = {}
    for key, (who, place, priority, state, created, sent, delivered, load, families, note) in demo_scenario.CONVOYS.items():
        provider = next(p for p in providers if who in p.name)
        upazila, district, locality, lat, lon = place
        lines = {r.category.value: r for r in provider.resources}
        moved_at = ago(delivered if delivered is not None else created)
        manifest = []
        for category, quantity in load.items():
            line = lines[category]
            if quantity > line.available_qty:
                raise ValueError(f"Convoy {key} takes more {category} than {provider.name} has.")
            line.available_qty -= quantity
            if delivered is not None:
                line.delivered_qty += quantity
            else:
                line.reserved_qty += quantity
            line.last_updated = moved_at
            manifest.append({"category": category, "item_name": line.item_name, "quantity": quantity,
                             "unit": line.unit, "resource_id": line.id})
        convoy = ReliefAssignment(
            provider_id=provider.id, created_by_user_id=operator.id,
            destination_division="Chittagong", destination_district=district, destination_upazila=upazila,
            destination_locality=locality, destination_lat=lat, destination_lon=lon,
            priority=AssignmentPriority(priority), status=AssignmentStatus(state),
            allocated_resources=json.dumps(manifest), target_households=families, target_people=families * 4,
            expected_delivery_time=ago(delivered - 1) if delivered is not None else now + timedelta(hours=5),
            dispatched_at=ago(sent) if sent is not None else None,
            delivered_at=ago(delivered) if delivered is not None else None,
            notes=note, created_at=ago(created), updated_at=moved_at,
        )
        if delivered is not None:
            convoy.deliveries = [ReliefDelivery(
                delivered_by_user_id=verifier.id, status=AssignmentStatus.DELIVERED, delivered_at=ago(delivered),
                people_served=families * 4, households_served=families, proof_notes=note,
                distribution_point=locality, created_at=ago(delivered),
                items=[DeliveryItem(resource_category=ResourceCategory(m["category"]), item_name=m["item_name"],
                                    quantity_delivered=m["quantity"], unit=m["unit"]) for m in manifest],
            )]
        db.add(convoy)
        db.flush()
        convoys[key] = convoy

    for i, row in enumerate(demo_scenario.REPORTS):
        hours, upazila, union, lat, lon, name, message, needs, severity, families, trapped, state = row[:12]
        people = row[12] if len(row) > 12 else families and families * 4
        convoy = convoys.get(state)
        if convoy:
            status = ReportStatus.RESOLVED if convoy.delivered_at else ReportStatus.IN_PROGRESS
        else:
            status = ReportStatus(state)
        checked = status not in (ReportStatus.UNVERIFIED, ReportStatus.PENDING_VERIFICATION, ReportStatus.REJECTED)
        report = CommunityReport(
            source=ReportSource.SMS, sender_phone=f"+88011{99100000 + i * 73127 % 900000:08d}", reporter_name=name,
            raw_message=message, division="Chittagong",
            district="Noakhali" if upazila in ("Companiganj", "Subarnachar") else "Feni",
            upazila=upazila, union=union, latitude=lat, longitude=lon,
            location_confidence="HIGH" if union else "MEDIUM", need_type=", ".join(needs) or None,
            severity=SeverityLevel(severity), households_affected=families, people_affected=people,
            is_trapped=trapped, is_medical_needed="Medicine" in needs, status=status,
            is_water_available="Water" not in needs, is_food_available="Food" not in needs,
            assignment_id=convoy.id if convoy else None, is_demo_data=True,
            created_at=ago(hours), updated_at=convoy.updated_at if convoy else ago(hours),
        )
        db.add(report)
        if checked:
            db.flush()
            place = db.query(Institution).filter(Institution.upazila == upazila).order_by(Institution.id).first()
            db.add(VerificationRecord(
                report_id=report.id, institution_id=place.id if place else None, verifier_id=verifier.id,
                reported_condition=VerificationCondition.SEVERELY_FLOODED if severity in ("CRITICAL", "SEVERE")
                else VerificationCondition.PARTIALLY_FLOODED,
                status=VerificationStatus.VERIFIED, notes="Confirmed by phone with the local contact.",
                verified_at=ago(max(hours - 0.7, 0.1)), is_demo_data=True,
            ))
    db.commit()
    print(f"Demo scenario seeded: {len(providers)} providers, {len(demo_scenario.REPORTS)} reports, {len(convoys)} convoys.")


def reset_scenario():
    """Replace all reports, providers, stock and convoys with a fresh demo scenario. Users, places and the audit log stay."""
    if settings.ENVIRONMENT.lower() == "production":
        sys.exit("Refusing to reset: this is a production environment.")
    if not settings.DATABASE_URL.startswith("sqlite"):
        sys.exit("Refusing to reset: only the local SQLite database is backed up automatically.")
    upgrade_schema()
    db = SessionLocal()
    path = db.get_bind().url.database
    backup = f"{os.path.splitext(path)[0]}.backup-{datetime.now():%Y%m%d-%H%M%S}.db"
    with sqlite3.connect(path) as source, sqlite3.connect(backup) as copy:
        source.backup(copy)
    print(f"Old data saved to {backup}")
    for model in (DeliveryItem, ReliefDelivery, VerificationRecord, Communication, CommunityReport, SMSMessage,
                  ReliefAssignment, ReliefResource, ReliefProvider):
        db.query(model).delete(synchronize_session=False)
    db.flush()
    seed_scenario(db)
    db.close()


def seed_demo_scenario():
    print("=== [ReliefNet] Initializing Database & Demonstration Scenario ===")
    upgrade_schema()
    db = SessionLocal()

    # 1. Geographic & Institution Data
    seed_geographic_data_if_empty(db, data_dir="data")

    if settings.ENVIRONMENT.lower() == "production":
        print("Production environment detected: skipping demo users and default passwords.")
        db.close()
        return

    # 2. System Users
    users_data = [
        {"email": "admin@reliefnet.bd", "name": "System Administrator", "role": UserRole.ADMIN},
        {"email": "operator@reliefnet.bd", "name": "HQ Emergency Operator", "role": UserRole.OPERATOR},
        {"email": "verifier@reliefnet.bd", "name": "Feni Field Verifier", "role": UserRole.VERIFIER},
        {"email": "provider@reliefnet.bd", "name": "BDRCS Relief Coordinator", "role": UserRole.RELIEF_PROVIDER},
        {"email": "viewer@reliefnet.bd", "name": "Public GIS Observer", "role": UserRole.VIEWER}
    ]

    for u_info in users_data:
        existing = db.query(User).filter(User.email == u_info["email"]).first()
        if not existing:
            user = User(
                email=u_info["email"],
                full_name=u_info["name"],
                hashed_password=get_password_hash("admin123" if "admin" in u_info["email"] else "operator123" if "operator" in u_info["email"] else "verifier123" if "verifier" in u_info["email"] else "provider123" if "provider" in u_info["email"] else "viewer123"),
                role=u_info["role"],
                is_active=True
            )
            db.add(user)
    db.commit()
    print("System users verified.")

    # 3. Demonstration scenario, only into a database without one
    if db.query(ReliefProvider).count() == 0 and db.query(CommunityReport).count() == 0:
        seed_scenario(db)

    # 4. Initial Audit Log
    db.add(AuditLog(
        action="SYSTEM_INITIALIZED",
        entity_type="System",
        actor_name="System Seed",
        details="ReliefNet Bangladesh initial disaster scenario seed loaded successfully."
    ))
    db.commit()
    db.close()
    print("=== [ReliefNet] Scenario Seed Completed Successfully! ===")

if __name__ == "__main__":
    if "--reset" in sys.argv[1:]:
        reset_scenario()
    else:
        seed_demo_scenario()
