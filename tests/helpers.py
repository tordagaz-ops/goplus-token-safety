"""Shared fixtures: a mocked upstream and an in-memory MCP session.

The unit suite never touches the network. A fake ``httpx`` transport stands in
for GoPlus, and :func:`session` connects a real MCP client to the real server
object over in-memory streams, so tool schemas, argument validation and JSON
serialisation are all exercised without spawning a process.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from mcp_goplus_safety.core import HttpClient
from mcp_goplus_safety.goplus import GoPlusClient
from mcp_goplus_safety.i18n import Locale
from mcp_goplus_safety.server import build_server

Handler = Callable[[httpx.Request], httpx.Response]

#: USDC on Base — a well-known, well-behaved token used across the suites.
USDC_BASE = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
#: WETH on Ethereum.
WETH_MAINNET = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def json_response(payload: Any, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=payload)


def token_payload(entry: dict[str, Any] | None, **overrides: Any) -> dict[str, Any]:
    """A GoPlus-shaped envelope with ``entry`` keyed by its contract address."""
    body: dict[str, Any] = {"code": 1, "message": "OK", "result": {}}
    if entry is not None:
        address = str(entry.get("contract_address") or USDC_BASE)
        body["result"] = {address.lower(): entry}
    body.update(overrides)
    return body


def make_client(
    handler: Handler, *, attempts: int = 2, base_delay: float = 0.01
) -> GoPlusClient:
    """A :class:`GoPlusClient` wired to ``handler`` instead of the network."""
    http = HttpClient(
        "https://api.gopluslabs.io",
        transport=httpx.MockTransport(handler),
        attempts=attempts,
        base_delay=base_delay,
        max_delay=0.02,
    )
    return GoPlusClient(http)


def constant_client(payload: Any, status: int = 200) -> GoPlusClient:
    return make_client(lambda request: json_response(payload, status))


def result_data(result: Any) -> dict[str, Any]:
    """Read a tool result as a plain dict, whatever FastMCP wrapped it in."""
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict) and structured:
        if set(structured) == {"result"} and isinstance(structured["result"], dict):
            return structured["result"]
        return structured
    text = "".join(
        getattr(block, "text", "")
        for block in getattr(result, "content", [])
        if getattr(block, "type", "") == "text"
    )
    return json.loads(text)


@asynccontextmanager
async def session(
    locale: str = "en", client: GoPlusClient | None = None
) -> AsyncIterator[Any]:
    """Connect an in-memory MCP client to a server built with ``client``."""
    server: FastMCP = build_server(Locale(locale), client)
    async with create_connected_server_and_client_session(server) as client_session:
        yield client_session
