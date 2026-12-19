"""Tests for the MCP server, using the SDK's in-process client."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from blueprint.mcp_server import create_mcp_server
from blueprint.workspace import Workspace
from tests.conftest import SPECS_DIR

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    shutil.copy(SPECS_DIR / "order_refund.json", tmp_path)
    return Workspace(tmp_path)


async def call(workspace: Workspace, tool: str, arguments: dict[str, Any]) -> Any:
    async with Client(create_mcp_server(workspace)) as client:
        result = await client.call_tool(tool, arguments)
    if result.is_error:
        return {"error": result.content[0].text}  # type: ignore[union-attr]
    return result.structured_content


async def test_exposes_the_expected_tools(workspace: Workspace) -> None:
    async with Client(create_mcp_server(workspace)) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
    assert tools == {
        "list_specs",
        "get_spec",
        "validate_spec",
        "save_spec",
        "allowed_events",
        "simulate",
        "generate_test_scenarios",
        "export_mermaid",
    }


async def test_list_and_get(workspace: Workspace) -> None:
    listing = await call(workspace, "list_specs", {})
    assert listing["result"][0]["id"] == "order_refund"
    spec = await call(workspace, "get_spec", {"spec_id": "order_refund"})
    assert spec["initial_state"] == "pending_payment"
    missing = await call(workspace, "get_spec", {"spec_id": "../etc/passwd"})
    assert "not a valid spec id" in missing["error"]


async def test_validate_and_save(workspace: Workspace, order_document: dict[str, Any]) -> None:
    broken = {**order_document, "id": "broken_copy", "initial_state": "nowhere"}
    report = await call(workspace, "validate_spec", {"spec": broken})
    assert report["valid"] is False

    refused = await call(workspace, "save_spec", {"spec": broken})
    assert "was not saved" in refused["error"]
    assert not workspace.exists("broken_copy")

    good = {**order_document, "id": "order_copy"}
    assert (await call(workspace, "save_spec", {"spec": good}))["valid"] is True
    assert workspace.exists("order_copy")


async def test_allowed_events(workspace: Workspace) -> None:
    result = await call(
        workspace,
        "allowed_events",
        {"spec_id": "order_refund", "state": "delivered", "context": {"days_since_delivery": 40}},
    )
    assert {item["event"]: item["enabled"] for item in result["result"]} == {
        "request_refund": False,
        "close": True,
    }
    unknown = await call(workspace, "allowed_events", {"spec_id": "order_refund", "state": "x"})
    assert "not a state" in unknown["error"]


async def test_simulate(workspace: Workspace) -> None:
    result = await call(
        workspace,
        "simulate",
        {
            "spec_id": "order_refund",
            "events": ["payment_succeeded", {"event": "ship", "actor": "warehouse"}],
            "context": {"order_total": 10},
        },
    )
    assert result["final_state"] == "shipped"
    bad = await call(workspace, "simulate", {"spec_id": "order_refund", "events": [{"x": 1}]})
    assert "Invalid simulation input" in bad["error"]


async def test_scenarios_mermaid_resource_and_prompt(workspace: Workspace) -> None:
    suite = await call(workspace, "generate_test_scenarios", {"spec_id": "order_refund"})
    assert suite["covered"] == suite["total"]
    async with Client(create_mcp_server(workspace)) as client:
        mermaid = await client.call_tool("export_mermaid", {"spec_id": "order_refund"})
        assert "stateDiagram-v2" in mermaid.content[0].text  # type: ignore[union-attr]
        resource = await client.read_resource("blueprint://specs/order_refund")
        assert json.loads(resource.contents[0].text)["id"] == "order_refund"  # type: ignore[union-attr]
        prompt = await client.get_prompt("implement_workflow", {"spec_id": "order_refund"})
        assert "generate_test_scenarios" in prompt.messages[0].content.text  # type: ignore[union-attr]
