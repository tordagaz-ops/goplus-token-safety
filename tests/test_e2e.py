"""End-to-end tests: a real ``python -m mcp_goplus_safety`` process over stdio.

These prove the published entry point works as an MCP server: handshake, tool
discovery, schema and payload shape. Everything except the explicitly live
cases runs against mocked-free logic (chain metadata, validation).
"""

from __future__ import annotations

import json

import pytest

from .helpers import USDC_BASE
from .mcp_stdio import StdioServer

pytestmark = [pytest.mark.e2e, pytest.mark.live]


def body(raw: dict) -> dict:
    """Unwrap a structured result, tolerating FastMCP's ``{"result": ...}`` form."""
    if isinstance(raw, dict) and set(raw) == {"result"} and isinstance(raw["result"], dict):
        return raw["result"]
    return raw


@pytest.fixture()
def server():
    with StdioServer() as running:
        running.initialize()
        yield running


def test_handshake_returns_protocol_and_server_info(server):
    result = server.initialize()
    assert "protocolVersion" in result["result"]
    assert result["result"]["serverInfo"]["name"] == "goplus-token-safety"


def test_server_advertises_both_tools(server):
    tools = {tool["name"]: tool for tool in server.list_tools()}
    assert set(tools) == {"check_token_safety", "list_supported_chains"}

    check = tools["check_token_safety"]
    assert check["annotations"]["readOnlyHint"] is True
    assert "token_address" in check["inputSchema"]["properties"]
    assert "chain_id" in check["inputSchema"]["properties"]
    assert check["inputSchema"]["required"] == ["token_address"]
    assert check["description"]

    assert tools["list_supported_chains"]["annotations"]["readOnlyHint"] is True


def test_instructions_are_exposed_during_handshake(server):
    result = server.initialize()
    assert result["result"].get("instructions")


def test_list_supported_chains_needs_no_network(server):
    data = body(server.payload("list_supported_chains"))
    assert data["count"] == 13
    ids = {row["chain_id"] for row in data["chains"]}
    assert {"1", "56", "137", "8453", "42161"} <= ids
    assert data["default_chain_id"] == "1"


def test_malformed_address_returns_a_structured_error(server):
    result = server.call_tool("check_token_safety", {"token_address": "0x123"})
    data = body(result.get("structuredContent") or json.loads(result["content"][0]["text"]))
    assert data["error"] == "invalid_address"
    assert data["message"]
    assert not result.get("isError", False)


def test_empty_address_returns_a_structured_error(server):
    data = body(server.payload("check_token_safety", {"token_address": ""}))
    assert data["error"] == "empty_address"


def test_unknown_chain_returns_a_structured_error(server):
    data = body(server.payload("check_token_safety", {"token_address": USDC_BASE, "chain_id": "solana"}))
    assert data["error"] == "unsupported_chain"
    assert "solana" in data["message"]


def test_locale_is_switchable_through_the_environment():
    with StdioServer(env={"MCP_LOCALE": "ru"}) as server:
        server.initialize()
        tools = {tool["name"]: tool for tool in server.list_tools()}
        assert "\u0430" in tools["check_token_safety"]["description"].lower()
        data = body(server.payload("check_token_safety", {"token_address": "bad"}))
        assert data["error"] == "invalid_address"
        assert "\u0430" in data["message"].lower()


def test_english_is_the_default_locale():
    with StdioServer() as server:
        server.initialize()
        tools = {tool["name"]: tool for tool in server.list_tools()}
        description = tools["check_token_safety"]["description"].lower()
        assert "honeypot" in description or "token" in description
        assert not any("\u0400" <= ch <= "\u04ff" for ch in description)


@pytest.mark.live
def test_live_lookup_of_a_blue_chip_token(server):
    data = body(
        server.payload(
            "check_token_safety",
            {"token_address": USDC_BASE, "chain_id": "8453"},
        )
    )
    if data.get("error") == "rate_limited":  # pragma: no cover - shared quota
        pytest.skip("GoPlus throttled the test run")
    assert "error" not in data, data
    assert data["chain_name"] == "Base"
    assert data["is_honeypot"] is False
    assert data["risk_level"] in {"low", "medium"}
    assert data["token_address"] == USDC_BASE.lower()
