"""Inventory ledger: stock may only move available -> reserved -> delivered (or back)."""

import json
import threading

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models.enums import ProviderType, ResourceCategory
from backend.app.models.provider import ReliefProvider, ReliefResource
from backend.app.services import inventory_service


@pytest.fixture()
def api(client, auth_headers_factory):
    headers = auth_headers_factory("OPERATOR")

    class Api:
        def request(self, method, path, body=None):
            return client.request(method, f"/api/v1{path}", json=body, headers=headers)

        def provider(self, *stock):
            res = self.request("POST", "/providers", {
                "name": "Ledger NGO", "type": "LOCAL_NGO", "contact_person": "Lead",
                "phone": "+8801811000000", "operating_upazilas": '["Sonagazi"]',
            })
            assert res.status_code == 201, res.text
            pid = res.json()["id"]
            for category, name, qty in stock:
                res = self.request("POST", f"/providers/{pid}/resources", {
                    "category": category, "item_name": name, "available_qty": qty,
                })
                assert res.status_code == 201, res.text
            return pid

        def assign(self, pid, *items):
            return self.request("POST", "/assignments", {
                "provider_id": pid, "destination_division": "Chittagong",
                "destination_district": "Feni", "destination_upazila": "Sonagazi",
                "allocated_resources": json.dumps([
                    {"category": c, "item_name": n, "quantity": q, "unit": "units"} for c, n, q in items
                ]),
            })

        def deliver(self, aid, status="DELIVERED", **items):
            body = {"assignment_id": aid, "people_served": 4, "households_served": 1, "status": status}
            if items:
                body["items"] = [
                    {"resource_category": c, "item_name": c, "quantity_delivered": q} for c, q in items.items()
                ]
            return self.request("POST", "/deliveries", body)

        def set_status(self, aid, status):
            return self.request("PATCH", f"/assignments/{aid}/status", {"status": status})

        def ledger(self, pid):
            resources = self.request("GET", f"/providers/{pid}").json()["resources"]
            return {
                r["item_name"]: (r["available_qty"], r["reserved_qty"], r["delivered_qty"])
                for r in resources
            }

    return Api()


def test_over_reservation_is_rejected_without_touching_any_stock(api):
    pid = api.provider(("FOOD", "Rice", 100), ("WATER", "Water", 10))
    res = api.assign(pid, ("FOOD", "Rice", 50), ("WATER", "Water", 11))
    assert res.status_code == 409
    assert "WATER (requested 11, available 10)" in res.json()["detail"]
    assert api.ledger(pid) == {"Rice": (100, 0, 0), "Water": (10, 0, 0)}


def test_split_entries_cannot_bypass_the_stock_check(api):
    pid = api.provider(("FOOD", "Rice", 100))
    assert api.assign(pid, ("FOOD", "Rice", 60), ("FOOD", "Rice", 60)).status_code == 409


def test_unstocked_category_is_rejected(api):
    assert api.assign(api.provider(), ("FOOD", "Rice", 1)).status_code == 409


@pytest.mark.parametrize("raw", [
    "not json", '{"category": "FOOD"}', '["FOOD"]',
    '[{"category": "GOLD", "quantity": 1}]',
    '[{"category": "FOOD", "quantity": -5}]',
    '[{"category": "FOOD", "quantity": 1.5}]',
    '[{"category": "FOOD", "quantity": true}]',
])
def test_malformed_manifest_is_rejected(raw):
    with pytest.raises(inventory_service.InvalidAllocation):
        inventory_service.parse_allocation(raw)


def test_reservation_spans_lines_and_returns_to_the_same_lines(api):
    pid = api.provider(("FOOD", "Rice", 30), ("FOOD", "Lentils", 50))
    aid = api.assign(pid, ("FOOD", "Lentils", 60)).json()["id"]
    # The named item is drawn first, the remainder from the other line.
    assert api.ledger(pid) == {"Rice": (20, 10, 0), "Lentils": (0, 50, 0)}
    assert api.set_status(aid, "CANCELLED").status_code == 200
    assert api.ledger(pid) == {"Rice": (30, 0, 0), "Lentils": (50, 0, 0)}


def test_cancelling_twice_releases_once(api):
    pid = api.provider(("FOOD", "Rice", 100))
    first = api.assign(pid, ("FOOD", "Rice", 40)).json()["id"]
    assert api.assign(pid, ("FOOD", "Rice", 30)).status_code == 201
    assert api.set_status(first, "CANCELLED").status_code == 200
    assert api.set_status(first, "CANCELLED").status_code == 409
    assert api.set_status(first, "DISPATCHED").status_code == 409
    assert api.ledger(pid) == {"Rice": (70, 30, 0)}


def test_second_delivery_on_a_closed_assignment_is_rejected(api):
    pid = api.provider(("FOOD", "Rice", 100))
    aid = api.assign(pid, ("FOOD", "Rice", 40)).json()["id"]
    assert api.deliver(aid, FOOD=40).status_code == 201
    assert api.deliver(aid, FOOD=40).status_code == 409
    assert api.set_status(aid, "CANCELLED").status_code == 409
    assert api.ledger(pid) == {"Rice": (60, 0, 40)}


def test_delivering_more_than_reserved_is_rejected(api):
    pid = api.provider(("FOOD", "Rice", 100))
    aid = api.assign(pid, ("FOOD", "Rice", 40)).json()["id"]
    assert api.deliver(aid, FOOD=41).status_code == 409
    assert api.deliver(aid, FOOD=-1).status_code == 422
    assert api.ledger(pid) == {"Rice": (60, 40, 0)}


def test_short_final_delivery_returns_the_remainder(api):
    pid = api.provider(("FOOD", "Rice", 100))
    aid = api.assign(pid, ("FOOD", "Rice", 40)).json()["id"]
    assert api.deliver(aid, FOOD=25).status_code == 201
    assert api.ledger(pid) == {"Rice": (75, 0, 25)}


def test_partial_deliveries_keep_the_remainder_reserved(api):
    pid = api.provider(("FOOD", "Rice", 100))
    aid = api.assign(pid, ("FOOD", "Rice", 40)).json()["id"]
    assert api.deliver(aid, "PARTIALLY_DELIVERED", FOOD=15).status_code == 201
    assert api.ledger(pid) == {"Rice": (60, 25, 15)}
    assert api.deliver(aid, FOOD=26).status_code == 409
    # Omitting items confirms everything outstanding.
    res = api.deliver(aid)
    assert res.status_code == 201, res.text
    assert [i["quantity_delivered"] for i in res.json()["items"]] == [25]
    assert api.ledger(pid) == {"Rice": (60, 0, 40)}


def test_cancel_after_partial_delivery_releases_only_the_remainder(api):
    pid = api.provider(("FOOD", "Rice", 100))
    aid = api.assign(pid, ("FOOD", "Rice", 40)).json()["id"]
    assert api.deliver(aid, "PARTIALLY_DELIVERED", FOOD=15).status_code == 201
    assert api.set_status(aid, "CANCELLED").status_code == 200
    assert api.ledger(pid) == {"Rice": (85, 0, 15)}


def test_delivered_status_cannot_bypass_the_ledger(api):
    pid = api.provider(("FOOD", "Rice", 100))
    aid = api.assign(pid, ("FOOD", "Rice", 40)).json()["id"]
    assert api.set_status(aid, "DELIVERED").status_code == 409
    assert api.deliver(aid, "CANCELLED", FOOD=1).status_code == 422
    assert api.ledger(pid) == {"Rice": (60, 40, 0)}


def test_reserved_stock_is_protected_from_manual_edits(api):
    pid = api.provider(("FOOD", "Rice", 100))
    aid = api.assign(pid, ("FOOD", "Rice", 40)).json()["id"]
    rid = api.request("GET", f"/providers/{pid}").json()["resources"][0]["id"]
    path = f"/providers/{pid}/resources/{rid}"
    assert api.request("PATCH", path, {"reserved_qty": 0}).status_code == 422
    assert api.request("PATCH", path, {"available_qty": -1}).status_code == 422
    assert api.request("PATCH", path, {"category": "WATER"}).status_code == 409
    assert api.request("DELETE", path).status_code == 409
    assert api.request("DELETE", f"/providers/{pid}").status_code == 409
    assert api.request("PATCH", path, {"available_qty": 80}).status_code == 200
    assert api.ledger(pid) == {"Rice": (80, 40, 0)}
    assert api.set_status(aid, "CANCELLED").status_code == 200
    assert api.request("DELETE", path).status_code == 204


def test_concurrent_reservations_cannot_overspend(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}", connect_args={"timeout": 30})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    with Session() as db:
        db.add(ReliefProvider(id=1, name="P", type=ProviderType.GOV, contact_person="C", phone="0"))
        db.add(ReliefResource(id=1, provider_id=1, category=ResourceCategory.FOOD, item_name="Rice", available_qty=100))
        db.commit()

    start = threading.Barrier(8)
    outcomes = []

    def reserve():
        with Session() as db:
            start.wait()
            try:
                inventory_service.reserve(db, 1, '[{"category": "FOOD", "quantity": 30}]')
                db.commit()
                outcomes.append("ok")
            except inventory_service.InventoryConflict:
                outcomes.append("conflict")

    threads = [threading.Thread(target=reserve) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(outcomes) == ["conflict"] * 5 + ["ok"] * 3
    with Session() as db:
        line = db.get(ReliefResource, 1)
        assert (line.available_qty, line.reserved_qty) == (10, 90)
    engine.dispose()
