"""
ReliefNet Model Context Protocol (MCP) Server

Standardized JSON-RPC 2.0 interface exposing ReliefNet disaster data,
flood scenarios, anchor shelters, relief inventory, gap analytics and
SMS NLU to LLM agents and autonomous triage workflows over stdio transport.

This module is deliberately only a transport.  Every tool's behaviour
lives in ``backend.app.mcp.tools``, which calls the same service layer
the REST API uses.  That means an agent and the web dashboard observe the
same database, and the tools can be tested without spawning a process.

Run with:
    python scripts/reliefnet_mcp_server.py
"""

import json
import logging
import os
import sys

# The server is launched as a script, so make sure the repo root is
# importable before pulling in the backend package.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("ReliefNetMCPServer")

from backend.app.mcp.tools import TOOL_HANDLERS, call_tool  # noqa: E402


def _force_logs_to_stderr():
    """
    Ensure log output never lands on stdout.

    stdout carries the JSON-RPC stream, so it must contain nothing but
    JSON-RPC frames.  The backend package installs a stdout logging
    handler at import time, so a client would otherwise fail parsing the
    first log record it encountered.

    Existing handlers are deliberately left alone: a test harness may have
    installed its own capture object on stdout, and re-pointing that
    handler would break the harness's capture teardown.  Instead the
    server's own logger is given an explicit stderr handler, and the root
    logger only gets a stderr handler when it has none at all.
    """
    # The server's own records must never reach stdout.
    if not any(
        isinstance(h, logging.StreamHandler) and getattr(h, "stream", None) is sys.stderr
        for h in logger.handlers
    ):
        stderr_handler = logging.StreamHandler(sys.stderr)
        stderr_handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        )
        logger.addHandler(stderr_handler)
    logger.propagate = False

    # If nothing is handling records at all, add a stderr sink.
    root = logging.getLogger()
    if not root.handlers:
        root.addHandler(logging.StreamHandler(sys.stderr))


_force_logs_to_stderr()


# Available MCP Tool Definitions
TOOLS = [
    {
        "name": "get_flood_inundation_extents",
        "description": "Retrieve active flood simulation scenarios and their inundation polygons for a district (e.g. 'Feni', 'Noakhali', 'Sylhet').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "district": {"type": "string", "description": "District name (e.g., 'Feni', 'Noakhali', 'Sylhet')"}
            },
            "required": ["district"]
        }
    },
    {
        "name": "search_nearby_shelters",
        "description": "Query verified public schools, colleges, and cyclone shelters (BANBEIS data) in a district or upazila for ground-truthing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "district": {"type": "string", "description": "District name"},
                "upazila": {"type": "string", "description": "Upazila name"},
                "limit": {"type": "integer", "description": "Maximum shelters to return (default 20)", "minimum": 1, "maximum": 100}
            },
            "required": ["district"]
        }
    },
    {
        "name": "check_relief_inventory",
        "description": "Query the double-entry relief inventory ledger (available, reserved, delivered, free) across humanitarian NGO providers, optionally filtered by category or upazila.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": ["FOOD", "WATER", "MEDICINE", "SHELTER", "BOAT", "HYGIENE"], "description": "Resource category"},
                "upazila": {"type": "string", "description": "Only providers operating in this upazila"}
            }
        }
    },
    {
        "name": "detect_spatial_gaps",
        "description": "Run the spatial gap & duplication detection engine to identify unreached flood sectors and aid duplication. Omit 'district' for the global picture.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "district": {"type": "string", "description": "District to analyze (optional; omit for all districts)"}
            }
        }
    },
    {
        "name": "parse_distress_sms",
        "description": "Parse bilingual (Bangla / English / Banglish) citizen SMS using the ReliefNet NLU engine, extracting location, needs, severity, household counts and the trapped flag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sms_body": {"type": "string", "description": "Raw inbound SMS text"},
                "sender": {"type": "string", "description": "Sender phone number (optional)"}
            },
            "required": ["sms_body"]
        }
    }
]


def _text_content(payload):
    """Wrap a tool payload in the MCP content envelope."""
    return {"content": [{"type": "text", "text": json.dumps(payload, default=str)}]}


def handle_rpc_request(req):
    """Handle one JSON-RPC request and return the response object."""
    method = req.get("method")
    req_id = req.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "reliefnet-mcp-server", "version": "1.1.0"}
            }
        }

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": TOOLS}
        }

    if method == "tools/call":
        params = req.get("params", {}) or {}
        tool_name = params.get("name")
        args = params.get("arguments", {}) or {}

        if tool_name not in TOOL_HANDLERS:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _text_content({
                    "status": "ERROR",
                    "error": f"Unknown tool: {tool_name}",
                    "available_tools": sorted(TOOL_HANDLERS.keys()),
                }),
            }

        payload = call_tool(tool_name, args)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": _text_content(payload),
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"}
    }


def main():
    """Serve JSON-RPC requests over stdio, one JSON object per line."""
    logger.info("ReliefNet MCP Server started on stdio transport.")
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
            res = handle_rpc_request(req)
            sys.stdout.write(json.dumps(res) + "\n")
            sys.stdout.flush()
        except Exception as e:
            logger.error(f"Error handling RPC: {e}")


if __name__ == "__main__":
    main()
