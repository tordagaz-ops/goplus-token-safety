"""MCP server: GoPlus token safety.

Two read-only tools over one cached upstream endpoint:

* ``check_token_safety`` — honeypot, taxes, contract powers and concrete warnings
* ``list_supported_chains`` — accepted chain ids and aliases

Note: annotations are evaluated eagerly here on purpose. Tool signatures are
built inside :func:`build_server` and reference the locale lookup closure, which
``from __future__ import annotations`` would turn into unresolvable strings.
"""

import os
import time
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from .chains import resolve_chain, supported_chains
from .core import UpstreamError, err
from .goplus import AddressFormatError, GoPlusClient, build_payload, normalize_address
from .i18n import Locale

__all__ = ["build_server", "main"]

SERVER_NAME = "goplus-token-safety"

_ERROR_KEYS = (
    "rate_limited",
    "timeout",
    "network_error",
    "upstream_unavailable",
    "upstream_rejected",
    "bad_payload",
    "unsupported_chain",
)


def _upstream_payload(
    exc: UpstreamError, locale: Locale, **extra: Any
) -> dict[str, Any]:
    """Translate an internal transport failure into a stable, localized payload."""
    key = exc.code if exc.code in _ERROR_KEYS else "upstream_unavailable"
    fields: dict[str, Any] = dict(extra)
    if exc.status is not None:
        fields["upstream_status"] = exc.status
    if exc.detail:
        fields["detail"] = exc.detail[:200]
    return err(exc.code, locale.t(f"err.{key}", **fields), **fields)


def _localize_warnings(
    items: list[dict[str, Any]], locale: Locale
) -> list[dict[str, Any]]:
    """Turn warning codes plus their parameters into readable sentences."""
    for item in items:
        code = item.get("code")
        if code:
            item["message"] = locale.t(f"warn.{code}", **(item.get("params") or {}))
    return items


def _checked_at() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def build_server(
    locale: Locale | None = None, client: GoPlusClient | None = None
) -> FastMCP:
    """Create the FastMCP server with descriptions rendered in ``locale``."""
    locale = locale or Locale()
    goplus = client or GoPlusClient()
    t = locale.t

    server = FastMCP(name=SERVER_NAME, instructions=t("server.instructions"))

    # ---------------------------------------------------------------- tools
    @server.tool(
        name="check_token_safety",
        description=t("tool.check_token_safety.description"),
        annotations=ToolAnnotations(
            title=t("tool.check_token_safety.title"),
            readOnlyHint=True,
            openWorldHint=True,
        ),
    )
    async def check_token_safety(
        token_address: Annotated[str, Field(description=t("param.token_address"))],
        chain_id: Annotated[str, Field(description=t("param.chain_id"))] = "1",
    ) -> dict[str, Any]:
        chain = resolve_chain(chain_id)
        if chain is None:
            return err(
                "unsupported_chain",
                t("err.unsupported_chain", chain=str(chain_id)[:32]),
                input=str(chain_id)[:64],
            )

        try:
            address = normalize_address(token_address)
        except AddressFormatError as exc:
            if exc.code == "empty":
                return err("empty_address", t("err.empty_address"))
            return err(
                "invalid_address",
                t("err.invalid_address", address=str(token_address)[:64]),
                input=str(token_address)[:64],
            )

        try:
            entry = await goplus.token_security(chain, address)
        except UpstreamError as exc:
            return _upstream_payload(exc, locale, chain=chain)

        if entry is None:
            return err(
                "not_found",
                t("err.not_found", address=address, chain=chain),
                chain_id=chain,
                token_address=address,
            )

        payload = build_payload(entry, chain, address)
        payload["checked_at"] = _checked_at()
        _localize_warnings(payload["warnings"], locale)

        unknown = payload.get("unknown_fields") or []
        if unknown:
            payload["unknown_fields_message"] = t(
                "msg.unknown_fields", fields=", ".join(unknown)
            )
        return payload

    @server.tool(
        name="list_supported_chains",
        description=t("tool.list_supported_chains.description"),
        annotations=ToolAnnotations(
            title=t("tool.list_supported_chains.title"),
            readOnlyHint=True,
            openWorldHint=True,
        ),
    )
    async def list_supported_chains() -> dict[str, Any]:
        rows = supported_chains()
        return {
            "count": len(rows),
            "chains": rows,
            "default_chain_id": "1",
            "source": "goplus",
        }

    return server


def main() -> None:
    """Entry point: stdio by default, streamable HTTP when ``MCP_TRANSPORT=http``."""
    locale = Locale()
    server = build_server(locale)
    transport = os.getenv("MCP_TRANSPORT", "stdio").strip().lower().replace("_", "-")
    if transport in {"http", "streamable-http"}:
        server.settings.host = os.getenv("MCP_HOST", "0.0.0.0")
        server.settings.port = int(os.getenv("MCP_PORT", "8000"))
        server.run(transport="streamable-http")
    else:
        server.run(transport="stdio")


if __name__ == "__main__":  # pragma: no cover
    main()
