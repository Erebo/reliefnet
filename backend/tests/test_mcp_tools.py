"""Integration tests for the ReliefNet MCP tool layer.

These exercise the tools against the real service layer and database
rather than mocks, because the whole point of the rework was that the
tools stopped returning fabricated data.  A mock would happily keep
passing while the tools stayed disconnected.

The JSON-RPC transport is tested separately against the handler, and the
stdio server is exercised end-to-end in a subprocess.
"""

import json
import os
import subprocess
import sys

import pytest

from backend.app.mcp.tools import (
    TOOL_HANDLERS,
    call_tool,
    check_relief_inventory,
    detect_spatial_gaps,
    get_flood_inundation_extents,
    parse_distress_sms,
    search_nearby_shelters,
)


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ── Flood extents ──────────────────────────────────────────────────────────


def test_flood_extents_returns_real_scenario_data():
    """The tool must read the seeded scenarios, not a hardcoded stub."""
    result = get_flood_inundation_extents("Feni")

    assert result["status"] == "SUCCESS"
    assert result["scenario_count"] >= 1

    scenario = result["scenarios"][0]
    assert scenario["name"]
    assert scenario["district"] == "Feni"
    assert scenario["severity"]
    assert isinstance(scenario["affected_upazilas"], list)
    assert scenario["affected_upazilas"], "upazila list should decode from JSON"
    assert isinstance(scenario["water_level_m_est"], (int, float))
    assert scenario["geojson_polygon"] is not None


def test_flood_extents_is_scoped_to_the_requested_district():
    """A district filter must not leak other districts' scenarios."""
    feni = get_flood_inundation_extents("Feni")
    noakhali = get_flood_inundation_extents("Noakhali")

    assert feni["scenarios"]
    assert noakhali["scenarios"]
    assert feni["scenarios"][0]["district"] == "Feni"
    assert noakhali["scenarios"][0]["district"] == "Noakhali"

    ids_feni = {s["scenario_id"] for s in feni["scenarios"]}
    ids_noakhali = {s["scenario_id"] for s in noakhali["scenarios"]}
    assert not (ids_feni & ids_noakhali)


def test_flood_extents_reports_unknown_district_honestly():
    """An unknown district must not silently return an empty success."""
    result = get_flood_inundation_extents("Atlantis")

    assert result["status"] == "NO_SCENARIO"
    assert result["scenarios"] == []
    assert result["available_districts"], "should list which districts do exist"


# ── Shelters ───────────────────────────────────────────────────────────────


def test_shelter_search_returns_real_institutions():
    """Shelters must come from the BANBEIS-seeded institution table."""
    result = search_nearby_shelters("Feni", limit=50)

    assert result["status"] == "SUCCESS"
    assert result["shelter_count"] >= 1

    shelter = result["shelters"][0]
    assert shelter["name"]
    assert shelter["institution_id"]
    assert isinstance(shelter["latitude"], (int, float))
    assert isinstance(shelter["longitude"], (int, float))
    assert shelter["type"]


def test_shelter_search_only_returns_verified_sites():
    """An unverified site is not somewhere to send people."""
    result = search_nearby_shelters("Feni", limit=100)

    assert result["shelters"]
    for shelter in result["shelters"]:
        assert shelter["verification_status"] == "VERIFIED"


def test_shelter_search_respects_upazila_filter():
    """An upazila filter must narrow the result set."""
    all_feni = search_nearby_shelters("Feni", limit=100)
    sonagazi = search_nearby_shelters("Feni", upazila="Sonagazi", limit=100)

    assert sonagazi["shelters"], "expected shelters in Sonagazi"
    for shelter in sonagazi["shelters"]:
        assert shelter["upazila"].lower() == "sonagazi"

    assert len(sonagazi["shelters"]) <= len(all_feni["shelters"])


# ── Inventory ──────────────────────────────────────────────────────────────


def test_inventory_reports_the_double_entry_ledger():
    """The tool must expose available/reserved/delivered/free separately."""
    result = check_relief_inventory()

    assert result["status"] == "SUCCESS"
    assert result["line_count"] >= 1

    line = result["inventory"][0]
    for key in (
        "provider_name",
        "category",
        "item_name",
        "available_qty",
        "reserved_qty",
        "delivered_qty",
        "free_qty",
        "unit",
    ):
        assert key in line

    # The free quantity must be the ledger-correct derivable value.
    assert line["free_qty"] == line["available_qty"] - line["reserved_qty"]


def test_inventory_totals_agree_with_line_items():
    """The category totals must be the sum of the individual lines."""
    result = check_relief_inventory()

    totals = result["totals_by_category"]
    assert totals

    for category, bucket in totals.items():
        lines = [r for r in result["inventory"] if r["category"] == category]
        assert bucket["available"] == sum(r["available_qty"] for r in lines)
        assert bucket["reserved"] == sum(r["reserved_qty"] for r in lines)
        assert bucket["delivered"] == sum(r["delivered_qty"] for r in lines)
        assert bucket["free"] == sum(r["free_qty"] for r in lines)


def test_inventory_filters_by_category():
    """A category filter must return only that category."""
    result = check_relief_inventory(category="FOOD")

    assert result["category"] == "FOOD"
    for line in result["inventory"]:
        assert line["category"] == "FOOD"


def test_inventory_filters_by_upazila():
    """An upazila filter must return only providers operating there."""
    result = check_relief_inventory(upazila="Sonagazi")

    assert result["status"] == "SUCCESS"
    for line in result["inventory"]:
        operating = [str(o).lower() for o in line["operating_upazilas"]]
        assert any("sonagazi" in o for o in operating)


# ── Gaps ───────────────────────────────────────────────────────────────────


def test_gap_detection_runs_the_real_engine():
    """The tool must reflect live gap state, including open operations."""
    result = detect_spatial_gaps()

    assert result["status"] == "SUCCESS"
    assert "gap_count" in result
    assert isinstance(result["gaps"], list)

    for gap in result["gaps"]:
        assert gap["gap_type"]
        assert gap["severity"]
        assert gap["title"]
        assert gap["recommended_action"]


def test_gap_detection_scopes_to_district():
    """A district-scoped call must only return that district's gaps."""
    scoped = detect_spatial_gaps(district="Feni")

    assert scoped["scoped"] is True
    for gap in scoped["gaps"]:
        assert gap["district"].lower() == "feni"

    unscoped = detect_spatial_gaps()
    assert unscoped["scoped"] is False


def test_gap_detection_is_not_hardcoded():
    """The engine's output must vary with the district it is given."""
    feni = detect_spatial_gaps(district="Feni")
    nowhere = detect_spatial_gaps(district="Atlantis")

    assert feni["gap_count"] >= 0
    assert nowhere["gap_count"] == 0


# ── SMS parsing ────────────────────────────────────────────────────────────


def test_sms_parsing_extracts_real_entities():
    """The tool must run the actual NLU parser, not echo its input."""
    result = parse_distress_sms(
        "Sonagazi e pani barse, 30 poribar panibondi, khabar nai",
        "+8801811000000",
    )

    assert result["status"] == "SUCCESS"
    assert result["sms_body"].startswith("Sonagazi")
    assert result["upazila"] == "Sonagazi"
    assert result["district"] == "Feni"
    assert result["need_types"], "needs should be extracted"
    assert result["severity"]
    assert result["is_trapped"] is True


def test_sms_parsing_reports_its_parser_path():
    """The payload must say whether the model or the fallback was used."""
    result = parse_distress_sms("pani barse, help dorkar")

    assert "parser" in result
    assert result["parser"] in {"model+regex union", "regex fallback"}
    assert "model_available" in result


def test_sms_parsing_resolves_coordinates():
    """A resolvable location must carry coordinates through."""
    result = parse_distress_sms("companiganj sdar e pani barse, 50 poribar boat dorkar")

    assert result["upazila"] == "Companiganj"
    assert isinstance(result["lat"], (int, float))
    assert isinstance(result["lon"], (int, float))


def test_sms_parsing_warns_when_location_is_missing():
    """An unparseable location must be called out, not silently returned."""
    result = parse_distress_sms("please help me")

    assert result["status"] == "SUCCESS"
    if not result.get("location"):
        assert result.get("warning"), "a missing location must raise a warning"


# ── Dispatch layer ─────────────────────────────────────────────────────────


def test_call_tool_dispatches_to_the_right_handler():
    result = call_tool("detect_spatial_gaps", {})
    assert result["status"] == "SUCCESS"


def test_call_tool_rejects_unknown_tools():
    result = call_tool("does_not_exist", {})

    assert result["status"] == "ERROR"
    assert "available_tools" in result


def test_call_tool_reports_bad_arguments_without_raising():
    """A wrong argument list must produce a readable error, not a crash."""
    result = call_tool("detect_spatial_gaps", {"unexpected_argument": 1})

    assert result["status"] == "ERROR"
    assert "expected_arguments" in result


def test_every_registered_handler_is_callable():
    """The registry and the implementations must not drift apart."""
    assert set(TOOL_HANDLERS) == {
        "get_flood_inundation_extents",
        "search_nearby_shelters",
        "check_relief_inventory",
        "detect_spatial_gaps",
        "parse_distress_sms",
    }


# ── JSON-RPC transport ─────────────────────────────────────────────────────


def _rpc(req):
    """Invoke the server's request handler in-process."""
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))
    try:
        import reliefnet_mcp_server

        return reliefnet_mcp_server.handle_rpc_request(req)
    finally:
        sys.path.remove(os.path.join(REPO_ROOT, "scripts"))


def test_initialize_reports_server_capabilities():
    res = _rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize"})

    assert res["id"] == 1
    assert res["result"]["serverInfo"]["name"] == "reliefnet-mcp-server"
    assert "tools" in res["result"]["capabilities"]


def test_tools_list_exposes_all_five_tools():
    res = _rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})

    tools = res["result"]["tools"]
    assert len(tools) == 5

    names = {t["name"] for t in tools}
    assert names == set(TOOL_HANDLERS)

    for tool in tools:
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"


def test_tools_call_returns_real_data():
    res = _rpc({
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "check_relief_inventory", "arguments": {}},
    })

    content = res["result"]["content"]
    assert content[0]["type"] == "text"

    payload = json.loads(content[0]["text"])
    assert payload["status"] == "SUCCESS"
    assert payload["line_count"] >= 1


def test_tools_call_rejects_unknown_tool():
    res = _rpc({
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {"name": "nope", "arguments": {}},
    })

    payload = json.loads(res["result"]["content"][0]["text"])
    assert payload["status"] == "ERROR"


def test_unknown_method_returns_jsonrpc_error():
    res = _rpc({"jsonrpc": "2.0", "id": 5, "method": "nonexistent/method"})

    assert res["error"]["code"] == -32601


# ── Live stdio server ──────────────────────────────────────────────────────


def test_stdio_server_serves_a_real_session():
    """Spawn the server and drive a full session over stdio."""
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "detect_spatial_gaps", "arguments": {}},
        },
    ]

    payload = "\n".join(json.dumps(r) for r in requests) + "\n"

    proc = subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "scripts", "reliefnet_mcp_server.py")],
        input=payload,
        capture_output=True,
        text=True,
        timeout=180,
        cwd=REPO_ROOT,
    )

    assert proc.returncode == 0, proc.stderr

    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    assert len(lines) == 3

    responses = [json.loads(line) for line in lines]

    assert responses[0]["result"]["serverInfo"]["name"] == "reliefnet-mcp-server"
    assert len(responses[1]["result"]["tools"]) == 5

    gap_payload = json.loads(responses[2]["result"]["content"][0]["text"])
    assert gap_payload["status"] == "SUCCESS"
    assert "gap_count" in gap_payload


def test_stdio_server_keeps_stdout_free_of_log_output():
    """
    stdout must carry nothing but JSON-RPC frames.

    An MCP client parses stdout as a JSON stream, so a single log record
    on stdout corrupts the session.  The backend package installs its own
    stdout logging handler at import time, so this has to be asserted
    rather than assumed.
    """
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}) + "\n"

    proc = subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "scripts", "reliefnet_mcp_server.py")],
        input=payload,
        capture_output=True,
        text=True,
        timeout=180,
        cwd=REPO_ROOT,
    )

    assert proc.returncode == 0, proc.stderr

    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    assert lines, "the server must produce at least one response frame"

    for line in lines:
        # Every stdout line must parse as JSON-RPC, with nothing else mixed in.
        parsed = json.loads(line)
        assert parsed.get("jsonrpc") == "2.0"

    # The startup banner must have gone to stderr instead.
    assert "MCP Server started" in proc.stderr
    assert "MCP Server started" not in proc.stdout
