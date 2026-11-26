"""Unit tests: pure logic, mocked upstream, in-memory MCP session.

Nothing here touches the network.
"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from mcp_goplus_safety.chains import chain_name, resolve_chain, supported_chains
from mcp_goplus_safety.core import UpstreamError
from mcp_goplus_safety.goplus import (
    HIGH_TAX_THRESHOLD,
    AddressFormatError,
    as_bool,
    as_float,
    as_int,
    as_tax,
    assess_risk,
    build_payload,
    normalize_address,
)
from mcp_goplus_safety.i18n import Locale, detect_locale

from .helpers import (
    USDC_BASE,
    WETH_MAINNET,
    constant_client,
    json_response,
    make_client,
    result_data,
    session,
    token_payload,
)

# --------------------------------------------------------------------- chains


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1", "1"),
        (1, "1"),
        (" 137 ", "137"),
        ("ethereum", "1"),
        ("ETH", "1"),
        ("mainnet", "1"),
        ("bsc", "56"),
        ("BNB Chain", "56"),
        ("bnb-chain", "56"),
        ("base", "8453"),
        ("Base", "8453"),
        ("arbitrum", "42161"),
        ("arb", "42161"),
        ("avalanche", "43114"),
        ("avax", "43114"),
        ("polygon-pos", "137"),
        ("zkSync Era", "324"),
    ],
)
def test_resolve_chain_accepts_ids_and_aliases(raw, expected):
    assert resolve_chain(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "   ", "solana", "the moon", "0x38"])
def test_resolve_chain_rejects_unknown(raw):
    assert resolve_chain(raw) is None


def test_chain_name_of_known_chain():
    assert chain_name("8453") == "Base"


def test_chain_name_of_unknown_chain_is_none():
    assert chain_name("999999") is None


def test_supported_chains_covers_every_known_chain():
    rows = supported_chains()
    assert len(rows) == 13
    ids = {row["chain_id"] for row in rows}
    assert {"1", "56", "137", "8453", "42161"} <= ids
    base = next(row for row in rows if row["chain_id"] == "8453")
    assert base["name"] == "Base"
    assert "base" in base["aliases"]


def test_every_alias_points_at_a_listed_chain():
    rows = supported_chains()
    ids = {row["chain_id"] for row in rows}
    for row in rows:
        assert row["aliases"], "each chain should advertise at least one alias"
        for alias in row["aliases"]:
            assert resolve_chain(alias) == row["chain_id"]


# -------------------------------------------------------------------- address


@pytest.mark.parametrize(
    "raw",
    [
        USDC_BASE,
        USDC_BASE.lower(),
        f"  {USDC_BASE}  ",
        WETH_MAINNET,
    ],
)
def test_normalize_address_returns_lowercase(raw):
    assert normalize_address(raw) == raw.strip().lower()


@pytest.mark.parametrize("raw", [None, "", "   "])
def test_normalize_address_rejects_empty(raw):
    with pytest.raises(AddressFormatError) as excinfo:
        normalize_address(raw)
    assert excinfo.value.code == "empty"


@pytest.mark.parametrize(
    "raw",
    [
        "0x123",
        USDC_BASE[:-1],
        f"{USDC_BASE}ff",
        "833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA0291Z",
        "not-an-address",
    ],
)
def test_normalize_address_rejects_malformed(raw):
    with pytest.raises(AddressFormatError) as excinfo:
        normalize_address(raw)
    assert excinfo.value.code == "invalid"


# -------------------------------------------------------------------- parsing


@pytest.mark.parametrize(
    "value,expected",
    [
        ("1", True),
        ("0", False),
        (1, True),
        (0, False),
        (True, True),
        (False, False),
        ("true", True),
        ("FALSE", False),
        (" yes ", True),
        (None, None),
        ("", None),
        ("maybe", None),
        ([], None),
    ],
)
def test_as_bool(value, expected):
    assert as_bool(value) is expected


def test_as_float_and_as_int_ignore_junk():
    assert as_float("0.05") == pytest.approx(0.05)
    assert as_float(None) is None
    assert as_float("abc") is None
    assert as_int("1234") == 1234
    assert as_int("12.9") == 12
    assert as_int("abc") is None


@pytest.mark.parametrize(
    "value,expected",
    [("0.05", 0.05), ("0", 0.0), ("5", 0.05), (15, 0.15), (None, None), ("0.999", 0.999)],
)
def test_as_tax_returns_fraction(value, expected):
    result = as_tax(value)
    if expected is None:
        assert result is None
    else:
        assert result == pytest.approx(expected)


def test_as_tax_does_not_divide_a_hundred_percent_tax():
    assert as_tax(1) == pytest.approx(1.0)


# ----------------------------------------------------------------- risk model


def test_honeypot_is_critical():
    level, warnings = assess_risk({"is_honeypot": "1"})
    assert level == "critical"
    assert [w["code"] for w in warnings] == ["honeypot"]


def test_cannot_sell_all_is_critical():
    level, warnings = assess_risk({"cannot_sell_all": "1"})
    assert level == "critical"
    assert "cannot_sell_all" in [w["code"] for w in warnings]


def test_hidden_owner_and_selfdestruct_are_high():
    level, warnings = assess_risk({"hidden_owner": "1", "selfdestruct": "1"})
    assert level == "high"
    assert {w["code"] for w in warnings} == {"hidden_owner", "selfdestruct"}


def test_high_taxes_raise_level_and_report_percentages():
    level, warnings = assess_risk({"buy_tax": "0.15", "sell_tax": "0.2"})
    assert level == "high"
    by_code = {w["code"]: w for w in warnings}
    assert by_code["high_buy_tax"]["params"]["pct"] == pytest.approx(15.0)
    assert by_code["high_sell_tax"]["params"]["pct"] == pytest.approx(20.0)


def test_tax_below_threshold_is_not_a_warning():
    level, warnings = assess_risk(
        {"buy_tax": str(HIGH_TAX_THRESHOLD / 2), "sell_tax": "0.01"}
    )
    assert level == "low"
    assert warnings == []


def test_tax_exactly_at_threshold_is_a_warning():
    level, _ = assess_risk({"buy_tax": str(HIGH_TAX_THRESHOLD)})
    assert level == "high"


def test_capability_flags_do_not_move_the_risk_level():
    entry = {
        "is_mintable": "1",
        "transfer_pausable": "1",
        "is_blacklisted": "1",
        "is_proxy": "1",
        "slippage_modifiable": "1",
        "owner_change_balance": "1",
        "is_open_source": "1",
        "is_in_dex": "1",
    }
    level, warnings = assess_risk(entry)
    assert level == "low"
    assert warnings == []


def test_unverified_source_is_medium():
    level, warnings = assess_risk({"is_open_source": "0"})
    assert level == "medium"
    assert warnings[0]["code"] == "not_open_source"


def test_known_danger_outranks_a_lesser_one():
    level, warnings = assess_risk(
        {"is_honeypot": "1", "is_open_source": "0", "hidden_owner": "1"}
    )
    assert level == "critical"
    severities = [w["severity"] for w in warnings]
    assert severities[0] == "critical"
    # Sorted by severity: critical, high, medium.
    assert severities == ["critical", "high", "medium"]


def test_unknown_values_produce_no_warnings():
    level, warnings = assess_risk({})
    assert level == "low"
    assert warnings == []


# --------------------------------------------------------------- build_payload


def test_build_payload_normalizes_flags_and_taxes():
    entry = {
        "token_name": "USD Coin",
        "token_symbol": "USDC",
        "is_honeypot": "0",
        "buy_tax": "0",
        "sell_tax": "0",
        "is_mintable": "1",
        "is_proxy": "1",
        "hidden_owner": "0",
        "is_open_source": "1",
        "holder_count": "1234",
        "holders": [
            {"address": "0xaaa", "percent": "0.05", "is_locked": "1"},
            {"address": "0xbbb", "percent": "0.60", "is_locked": "0"},
        ],
    }
    payload = build_payload(entry, "8453", USDC_BASE)

    assert payload["is_honeypot"] is False
    assert payload["is_mintable"] is True
    assert payload["is_proxy"] is True
    assert payload["hidden_owner"] is False
    assert payload["buy_tax"] == pytest.approx(0.0)
    assert payload["sell_tax_pct"] == pytest.approx(0.0)
    assert payload["chain_name"] == "Base"
    assert payload["token_address"] == USDC_BASE
    assert payload["holder_count"] == 1234


def test_build_payload_sorts_holders_and_reports_percent():
    entry = {
        "holders": [
            {"address": "0xsmall", "percent": "0.01", "is_locked": "0"},
            {"address": "0xbig", "percent": "0.42", "is_locked": "1"},
        ]
    }
    holders = build_payload(entry, "1", USDC_BASE)["top_holders"]
    assert [row["address"] for row in holders] == ["0xbig", "0xsmall"]
    assert holders[0]["percent"] == pytest.approx(42.0)
    assert holders[0]["is_locked"] is True


def test_build_payload_caps_holders_at_five():
    entry = {"holders": [{"address": f"0x{i}", "percent": "0.01"} for i in range(9)]}
    assert len(build_payload(entry, "1", USDC_BASE)["top_holders"]) == 5


def test_missing_fields_are_null_and_listed_as_unknown():
    payload = build_payload({"token_symbol": "X"}, "1", USDC_BASE)
    assert payload["is_honeypot"] is None
    assert payload["unknown_fields"] == [
        "is_honeypot",
        "buy_tax",
        "sell_tax",
        "is_mintable",
        "is_proxy",
        "hidden_owner",
        "is_open_source",
        "cannot_sell_all",
    ]


def test_reported_fields_are_not_listed_as_unknown():
    payload = build_payload(
        {
            "is_honeypot": "0",
            "buy_tax": "0",
            "sell_tax": "0",
            "is_mintable": "1",
            "is_proxy": "0",
            "hidden_owner": "0",
            "is_open_source": "1",
            "cannot_sell_all": "0",
        },
        "1",
        USDC_BASE,
    )
    assert payload["unknown_fields"] == []


def test_build_payload_always_names_the_source():
    assert build_payload({}, "1", USDC_BASE)["source"] == "goplus"


# ---------------------------------------------------------------- GoPlusClient


def test_client_returns_entry_for_known_token():
    client = constant_client(token_payload({"is_honeypot": "0"}))
    entry = asyncio.run(client.token_security("1", USDC_BASE))
    assert entry == {"is_honeypot": "0"}


def test_client_returns_none_when_result_is_empty():
    client = constant_client(token_payload(None))
    assert asyncio.run(client.token_security("1", USDC_BASE)) is None


def test_client_falls_back_to_checksummed_key():
    payload = {"code": 1, "message": "OK", "result": {USDC_BASE: {"is_honeypot": "1"}}}
    client = constant_client(payload)
    entry = asyncio.run(client.token_security("1", USDC_BASE))
    assert entry == {"is_honeypot": "1"}


def test_client_maps_rate_limit_code():
    client = constant_client({"code": 4029, "message": "too many requests"})
    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(client.token_security("1", USDC_BASE))
    assert excinfo.value.code == "rate_limited"
    assert excinfo.value.retriable is True


def test_client_maps_unsupported_chain_code():
    client = constant_client({"code": 2022, "message": "chain not supported"})
    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(client.token_security("999999", USDC_BASE))
    assert excinfo.value.code == "unsupported_chain"


def test_client_rejects_non_dict_payload():
    client = constant_client([1, 2, 3])
    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(client.token_security("1", USDC_BASE))
    assert excinfo.value.code == "bad_payload"


def test_client_caches_repeated_lookups():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return json_response(token_payload({"is_honeypot": "0"}))

    client = make_client(handler)

    async def twice() -> None:
        await client.token_security("1", USDC_BASE)
        await client.token_security("1", USDC_BASE)

    asyncio.run(twice())
    assert calls["n"] == 1


def test_client_retries_a_server_error_then_succeeds():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, text="unavailable")
        return json_response(token_payload({"is_honeypot": "0"}))

    client = make_client(handler, attempts=2)
    entry = asyncio.run(client.token_security("1", USDC_BASE))
    assert entry is not None
    assert calls["n"] == 2


def test_client_gives_up_after_attempts():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503, text="unavailable")

    client = make_client(handler, attempts=2)
    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(client.token_security("1", USDC_BASE))
    assert excinfo.value.retriable is True
    assert calls["n"] == 2


def test_client_does_not_retry_a_client_error():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(400, text="bad request")

    client = make_client(handler, attempts=3)
    with pytest.raises(UpstreamError):
        asyncio.run(client.token_security("1", USDC_BASE))
    assert calls["n"] == 1


def test_client_requests_the_documented_endpoint():
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return json_response(token_payload({"is_honeypot": "0"}))

    client = make_client(handler)
    asyncio.run(client.token_security("8453", USDC_BASE.lower()))
    assert "/api/v1/token_security/8453" in seen["url"]
    assert "contract_addresses=" in seen["url"]


# ------------------------------------------------------------------- tool layer


def test_tool_reports_a_honeypot_in_real_booleans():
    entry = {
        "token_symbol": "SCAM",
        "is_honeypot": "1",
        "cannot_sell_all": "1",
        "buy_tax": "0.05",
        "sell_tax": "0.99",
    }

    async def run() -> dict:
        async with session("en", constant_client(token_payload(entry))) as client:
            return result_data(
                await client.call_tool(
                    "check_token_safety",
                    {"token_address": USDC_BASE, "chain_id": "8453"},
                )
            )

    data = asyncio.run(run())
    assert data["is_honeypot"] is True
    assert data["buy_tax"] == pytest.approx(0.05)
    assert data["sell_tax"] == pytest.approx(0.99)
    assert data["risk_level"] == "critical"
    codes = [warning["code"] for warning in data["warnings"]]
    assert "honeypot" in codes
    assert data["checked_at"].endswith("Z")


def test_tool_localizes_warning_messages():
    entry = {"is_honeypot": "1"}

    async def run(locale: str) -> dict:
        async with session(locale, constant_client(token_payload(entry))) as client:
            return result_data(
                await client.call_tool("check_token_safety", {"token_address": USDC_BASE})
            )

    english = asyncio.run(run("en"))
    russian = asyncio.run(run("ru"))
    assert english["warnings"][0]["message"].startswith("Honeypot")
    assert russian["warnings"][0]["message"] != english["warnings"][0]["message"]


def test_tool_defaults_to_ethereum():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return json_response(token_payload({"is_honeypot": "0"}))

    async def run() -> dict:
        async with session("en", make_client(handler)) as client:
            return result_data(
                await client.call_tool("check_token_safety", {"token_address": USDC_BASE})
            )

    data = asyncio.run(run())
    assert data["chain_id"] == "1"
    assert data["chain_name"] == "Ethereum"
    assert "/token_security/1" in seen[0]


def test_tool_accepts_a_chain_alias():
    async def run() -> dict:
        async with session("en", constant_client(token_payload({"is_honeypot": "0"}))) as client:
            return result_data(
                await client.call_tool(
                    "check_token_safety",
                    {"token_address": USDC_BASE, "chain_id": "base"},
                )
            )

    data = asyncio.run(run())
    assert data["chain_id"] == "8453"
    assert data["chain_name"] == "Base"


def test_tool_reports_an_empty_address():
    async def run() -> dict:
        async with session("en", constant_client(token_payload(None))) as client:
            return result_data(
                await client.call_tool("check_token_safety", {"token_address": " "})
            )

    assert asyncio.run(run())["error"] == "empty_address"


def test_tool_reports_a_malformed_address_without_calling_upstream():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return json_response(token_payload(None))

    async def run() -> dict:
        async with session("en", make_client(handler)) as client:
            return result_data(
                await client.call_tool("check_token_safety", {"token_address": "0x123"})
            )

    data = asyncio.run(run())
    assert data["error"] == "invalid_address"
    assert calls["n"] == 0


def test_tool_reports_an_unknown_chain_name_without_calling_upstream():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return json_response(token_payload(None))

    async def run() -> dict:
        async with session("en", make_client(handler)) as client:
            return result_data(
                await client.call_tool(
                    "check_token_safety",
                    {"token_address": USDC_BASE, "chain_id": "solana"},
                )
            )

    data = asyncio.run(run())
    assert data["error"] == "unsupported_chain"
    assert calls["n"] == 0


def test_tool_maps_an_upstream_unsupported_chain():
    async def run() -> dict:
        client = constant_client({"code": 2022, "message": "chain not supported"})
        async with session("en", client) as session_client:
            return result_data(
                await session_client.call_tool(
                    "check_token_safety",
                    {"token_address": USDC_BASE, "chain_id": "999999"},
                )
            )

    data = asyncio.run(run())
    assert data["error"] == "unsupported_chain"
    assert "999999" in data["message"]


def test_tool_reports_not_found_for_an_unknown_contract():
    async def run() -> dict:
        async with session("en", constant_client(token_payload(None))) as client:
            return result_data(
                await client.call_tool("check_token_safety", {"token_address": USDC_BASE})
            )

    data = asyncio.run(run())
    assert data["error"] == "not_found"
    assert data["token_address"] == USDC_BASE.lower()


def test_tool_reports_rate_limiting_with_a_readable_message():
    async def run(locale: str) -> dict:
        client = constant_client({"code": 4029, "message": "too many requests"})
        async with session(locale, client) as client_session:
            return result_data(
                await client_session.call_tool(
                    "check_token_safety", {"token_address": USDC_BASE}
                )
            )

    english = asyncio.run(run("en"))
    spanish = asyncio.run(run("es"))
    assert english["error"] == "rate_limited"
    assert "rate limit" in english["message"].lower()
    assert spanish["message"] != english["message"]


def test_list_supported_chains_tool():
    async def run() -> dict:
        async with session("en", constant_client(token_payload(None))) as client:
            return result_data(await client.call_tool("list_supported_chains", {}))

    data = asyncio.run(run())
    assert data["count"] == 13
    assert data["default_chain_id"] == "1"
    assert any(row["chain_id"] == "8453" for row in data["chains"])


def test_tools_are_marked_read_only():
    async def run() -> list:
        async with session("en", constant_client(token_payload(None))) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(run())
    assert {tool.name for tool in tools} == {"check_token_safety", "list_supported_chains"}
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.readOnlyHint is True
        assert tool.inputSchema["type"] == "object"


def test_tool_descriptions_follow_the_locale():
    async def run(locale: str) -> str:
        async with session(locale, constant_client(token_payload(None))) as client:
            tools = (await client.list_tools()).tools
            return next(t.description or "" for t in tools if t.name == "check_token_safety")

    english = asyncio.run(run("en"))
    spanish = asyncio.run(run("es"))
    assert english and spanish
    assert english != spanish


# ------------------------------------------------------------------ localization


def test_detect_locale_understands_posix_values(monkeypatch):
    monkeypatch.setenv("LANG", "ru_RU.UTF-8")
    monkeypatch.delenv("MCP_LOCALE", raising=False)
    monkeypatch.delenv("LANGUAGE", raising=False)
    assert detect_locale() == "ru"


def test_detect_locale_defaults_to_english(monkeypatch):
    for name in ("MCP_LOCALE", "LANGUAGE", "LANG"):
        monkeypatch.delenv(name, raising=False)
    assert detect_locale() == "en"


def test_unknown_locale_falls_back_to_english():
    assert Locale("de").code == "en"


def test_locale_reads_environment_when_no_code_given(monkeypatch):
    monkeypatch.setenv("MCP_LOCALE", "es")
    assert Locale().code == "es"


def test_locale_never_raises_for_unknown_keys():
    assert Locale("en").t("no.such.key") == "no.such.key"


def test_locale_tolerates_missing_format_arguments():
    assert "{pct}" in Locale("en").t("warn.high_buy_tax")


def test_every_locale_has_the_same_keys():
    from mcp_goplus_safety.i18n import MESSAGES

    english = set(MESSAGES["en"])
    for code in ("es", "ru"):
        assert set(MESSAGES[code]) == english, f"{code} is missing keys"
