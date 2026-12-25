"""
ReliefNet — Inventory ledger.

The only place stock moves between the three ledger states:

    available --reserve--> reserved --deliver--> delivered
        ^                      |
        +-------release--------+

`available_qty` already excludes reserved stock, so it *is* the free quantity;
never subtract `reserved_qty` from it again.  Each movement keeps
`available + reserved + delivered` constant for the resource line.

Functions here validate before they mutate and never commit: the caller owns
the transaction, so stock and assignment status always change together.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import update
from sqlalchemy.orm import Session

from backend.app.models.assignment import ReliefAssignment
from backend.app.models.enums import AssignmentStatus, ResourceCategory
from backend.app.models.provider import ReliefResource

# No stock is held for an assignment once it reaches one of these.
CLOSED_STATUSES = {AssignmentStatus.DELIVERED, AssignmentStatus.CANCELLED}


class InvalidAllocation(ValueError):
    """The allocation manifest is malformed."""


class InventoryConflict(ValueError):
    """The request is well-formed but the ledger cannot honour it."""


def parse_allocation(raw: str) -> List[Dict[str, Any]]:
    """Validate an allocation manifest, dropping zero-quantity entries."""
    try:
        entries = json.loads(raw)
    except (TypeError, ValueError):
        raise InvalidAllocation("allocated_resources must be valid JSON.")
    if not isinstance(entries, list):
        raise InvalidAllocation("allocated_resources must be a JSON list.")

    items: List[Dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise InvalidAllocation("Each allocated resource must be an object.")
        try:
            category = ResourceCategory(str(entry.get("category", "")).upper())
        except ValueError:
            raise InvalidAllocation(f"Unknown resource category: {entry.get('category')!r}.")
        try:
            quantity = int(str(entry.get("quantity", 0)))
        except ValueError:
            quantity = -1
        if quantity < 0:
            raise InvalidAllocation(
                f"Quantity for {category.value} must be a whole number of 0 or more."
            )
        if quantity > 0:
            items.append({**entry, "category": category.value, "quantity": quantity})
    return items


def lock_assignment(db: Session, assignment_id: int) -> Optional[ReliefAssignment]:
    """
    Load an assignment with its row locked until the transaction ends.

    A no-op UPDATE is used because it serialises writers on both PostgreSQL
    and SQLite (which ignores SELECT ... FOR UPDATE).
    """
    db.execute(
        update(ReliefAssignment)
        .where(ReliefAssignment.id == assignment_id)
        .values(updated_at=ReliefAssignment.updated_at)
        .execution_options(synchronize_session=False)
    )
    return (
        db.query(ReliefAssignment)
        .populate_existing()
        .filter(ReliefAssignment.id == assignment_id)
        .first()
    )


def lock_provider_stock(db: Session, provider_id: int) -> List[ReliefResource]:
    """Load a provider's resource lines, locked until the transaction ends."""
    db.execute(
        update(ReliefResource)
        .where(ReliefResource.provider_id == provider_id)
        .values(last_updated=ReliefResource.last_updated)
        .execution_options(synchronize_session=False)
    )
    return (
        db.query(ReliefResource)
        .populate_existing()
        .filter(ReliefResource.provider_id == provider_id)
        .order_by(ReliefResource.id)
        .all()
    )


def reserve(db: Session, provider_id: int, raw_allocation: str) -> str:
    """
    Reserve a manifest against a provider's stock, all or nothing.

    Returns the manifest to store.  Every entry carries the `resource_id` it
    was reserved from, so the same line is credited on delivery or release.
    """
    items = parse_allocation(raw_allocation)
    lines = lock_provider_stock(db, provider_id)
    free = {line.id: max(0, line.available_qty) for line in lines}

    requested: Dict[str, int] = {}
    for item in items:
        requested[item["category"]] = requested.get(item["category"], 0) + item["quantity"]
    shortages = []
    for category, quantity in requested.items():
        available = sum(free[line.id] for line in lines if line.category.value == category)
        if quantity > available:
            shortages.append(f"{category} (requested {quantity}, available {available})")
    if shortages:
        raise InventoryConflict("Insufficient stock: " + "; ".join(shortages) + ".")

    manifest: List[Dict[str, Any]] = []
    for item in items:
        remaining = item["quantity"]
        candidates = [line for line in lines if line.category.value == item["category"]]
        # Draw from the named item first when the provider stocks it.
        candidates.sort(key=lambda line: line.item_name != item.get("item_name"))
        for line in candidates:
            taken = min(remaining, free[line.id])
            if taken <= 0:
                continue
            free[line.id] -= taken
            remaining -= taken
            line.available_qty -= taken
            line.reserved_qty += taken
            manifest.append({**item, "quantity": taken, "resource_id": line.id})
    return json.dumps(manifest, ensure_ascii=False)


def _outstanding(assignment: ReliefAssignment) -> List[Dict[str, Any]]:
    """
    Manifest entries less what earlier deliveries already handed over.

    Deliveries consume entries of a category in manifest order, so this can
    be derived from the delivery records without storing extra state.
    """
    delivered: Dict[str, int] = {}
    for delivery in assignment.deliveries:
        for item in delivery.items:
            key = item.resource_category.value
            delivered[key] = delivered.get(key, 0) + item.quantity_delivered

    outstanding = []
    for item in parse_allocation(assignment.allocated_resources):
        used = min(item["quantity"], delivered.get(item["category"], 0))
        delivered[item["category"]] = delivered.get(item["category"], 0) - used
        if item["quantity"] > used:
            outstanding.append({**item, "quantity": item["quantity"] - used})
    return outstanding


def _line_for(lines: List[ReliefResource], item: Dict[str, Any]) -> Optional[ReliefResource]:
    if "resource_id" in item:
        return next((line for line in lines if line.id == item["resource_id"]), None)
    # Assignments created before resource_id was recorded were always reserved
    # against the provider's first line in the category.
    return next((line for line in lines if line.category.value == item["category"]), None)


def _release(lines: List[ReliefResource], items: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    released: Dict[str, int] = {}
    for item in items:
        line = _line_for(lines, item)
        if line is None:
            continue
        quantity = min(item["quantity"], line.reserved_qty)
        if quantity <= 0:
            continue
        line.reserved_qty -= quantity
        line.available_qty += quantity
        released[item["category"]] = released.get(item["category"], 0) + quantity
    return released


def release(db: Session, assignment: ReliefAssignment) -> Dict[str, int]:
    """Return everything an assignment still holds to available stock."""
    lines = lock_provider_stock(db, assignment.provider_id)
    return _release(lines, _outstanding(assignment))


def deliver(
    db: Session,
    assignment: ReliefAssignment,
    quantities: Optional[Iterable[Tuple[ResourceCategory, int]]],
    final: bool,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """
    Move reserved stock to delivered.

    `quantities` of None means everything outstanding.  A `final` delivery
    returns whatever was not handed over to available stock.  Call before
    adding the new delivery record.  Returns (moved entries, released totals).
    """
    outstanding = _outstanding(assignment)
    held: Dict[str, int] = {}
    for item in outstanding:
        held[item["category"]] = held.get(item["category"], 0) + item["quantity"]

    if quantities is None:
        requested = dict(held)
    else:
        requested = {}
        for category, quantity in quantities:
            requested[category.value] = requested.get(category.value, 0) + quantity

    excess = [
        f"{category} (delivering {quantity}, outstanding {held.get(category, 0)})"
        for category, quantity in requested.items()
        if quantity > held.get(category, 0)
    ]
    if excess:
        raise InventoryConflict(
            "Delivery exceeds what is reserved for this assignment: " + "; ".join(excess) + "."
        )

    lines = lock_provider_stock(db, assignment.provider_id)
    moved: List[Dict[str, Any]] = []
    leftover: List[Dict[str, Any]] = []
    for item in outstanding:
        taken = min(item["quantity"], requested.get(item["category"], 0))
        if taken > 0:
            requested[item["category"]] -= taken
            line = _line_for(lines, item)
            if line is not None:
                line.reserved_qty = max(0, line.reserved_qty - taken)
                line.delivered_qty += taken
            moved.append({**item, "quantity": taken})
        if item["quantity"] > taken:
            leftover.append({**item, "quantity": item["quantity"] - taken})

    return moved, _release(lines, leftover) if final else {}


def describe(quantities: Dict[str, int]) -> str:
    """Render category totals for an audit entry."""
    return ", ".join(f"{category} {quantity}" for category, quantity in quantities.items()) or "none"
