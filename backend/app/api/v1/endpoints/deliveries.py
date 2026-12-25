from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.security import require_role
from backend.app.models.delivery import ReliefDelivery, DeliveryItem
from backend.app.models.report import CommunityReport
from backend.app.models.user import User
from backend.app.models.enums import AssignmentStatus, ReportStatus
from backend.app.schemas.delivery import DeliveryOut, DeliveryCreate, DeliveryItemCreate
from backend.app.services import inventory_service
from backend.app.services.audit_service import log_audit_event

router = APIRouter()


@router.get("", response_model=List[DeliveryOut])
def list_deliveries(
    assignment_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "OPERATOR", "VERIFIER", "RELIEF_PROVIDER"])),
):
    """Retrieve ground-truth relief deliveries."""
    query = db.query(ReliefDelivery)
    if assignment_id:
        query = query.filter(ReliefDelivery.assignment_id == assignment_id)
    return query.order_by(ReliefDelivery.delivered_at.desc()).all()


@router.post("", response_model=DeliveryOut, status_code=status.HTTP_201_CREATED)
def record_delivery_confirmation(
    delivery_in: DeliveryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "OPERATOR", "RELIEF_PROVIDER"])),
):
    """
    Submits ground delivery confirmation with actual quantities served.
    Deducts reserved resources, credits delivered resources in provider ledger,
    advances assignment to DELIVERED / PARTIALLY_DELIVERED, and resolves linked reports.

    Omitting `items` confirms everything still outstanding.  A DELIVERED
    confirmation closes the assignment and returns undelivered stock.
    """
    if delivery_in.status not in (AssignmentStatus.DELIVERED, AssignmentStatus.PARTIALLY_DELIVERED):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Delivery status must be DELIVERED or PARTIALLY_DELIVERED."
        )

    assignment = inventory_service.lock_assignment(db, delivery_in.assignment_id)
    if not assignment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relief Assignment not found")
    if assignment.status in inventory_service.CLOSED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Assignment is already {assignment.status.value}; no further delivery can be recorded."
        )

    try:
        moved, released = inventory_service.deliver(
            db,
            assignment,
            None if delivery_in.items is None
            else [(i.resource_category, i.quantity_delivered) for i in delivery_in.items],
            final=delivery_in.status == AssignmentStatus.DELIVERED,
        )
    except inventory_service.InvalidAllocation as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Stored manifest is unusable: {e}")
    except inventory_service.InventoryConflict as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))

    delivery = ReliefDelivery(
        assignment_id=assignment.id,
        delivered_by_user_id=current_user.id,
        status=delivery_in.status,
        delivered_at=datetime.now(timezone.utc),
        people_served=delivery_in.people_served,
        households_served=delivery_in.households_served,
        proof_notes=delivery_in.proof_notes,
        distribution_point=delivery_in.distribution_point or f"{assignment.destination_upazila} Relief Center"
    )
    db.add(delivery)
    db.flush()

    items = delivery_in.items
    if items is None:
        items = [
            DeliveryItemCreate(
                resource_category=m["category"],
                item_name=str(m.get("item_name") or m["category"]),
                quantity_delivered=m["quantity"],
                unit=str(m.get("unit") or "units"),
            )
            for m in moved
        ]
    for item in items:
        if item.quantity_delivered == 0:
            continue
        d_item = DeliveryItem(
            delivery_id=delivery.id,
            resource_category=item.resource_category,
            item_name=item.item_name,
            quantity_delivered=item.quantity_delivered,
            unit=item.unit
        )
        db.add(d_item)

    # Update assignment status
    assignment.status = delivery_in.status
    assignment.delivered_at = datetime.now(timezone.utc)

    # Resolve linked reports
    db.query(CommunityReport).filter(
        CommunityReport.assignment_id == assignment.id
    ).update({"status": ReportStatus.RESOLVED}, synchronize_session=False)

    db.commit()
    db.refresh(delivery)

    log_audit_event(
        db=db,
        action="DELIVERY_CONFIRMED",
        entity_type="ReliefDelivery",
        entity_id=delivery.id,
        user_id=current_user.id,
        actor_name=current_user.full_name,
        details=f"Confirmed delivery for Assignment #{assignment.id}: {delivery.people_served} people ({delivery.households_served} households) served in {assignment.destination_upazila}"
        + (f"; undelivered stock released: {inventory_service.describe(released)}" if released else "")
    )

    return delivery
