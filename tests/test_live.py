"""Live tests against the real GoPlus public API.

Run with ``pytest -m live``. They use well-known contracts, so a failure here
means either the provider changed its contract or the network is unavailable —
both worth knowing about before a release.
"""

from __future__ import annotations

import asyncio

import pytest

from mcp_goplus_safety.core import UpstreamError
from mcp_goplus_safety.goplus import GoPlusClient, build_payload, normalize_address

from .helpers import USDC_BASE, WETH_MAINNET

pytestmark = pytest.mark.live


def lookup(chain_id: str, address: str) -> dict:
    """Fetch and normalise one token, using a fresh client per call."""

    async def run() -> dict:
        client = GoPlusClient()
        try:
            entry = await client.token_security(chain_id, address)
        finally:
            await client.aclose()
        assert entry is not None, f"no data returned for {address} on {chain_id}"
        return build_payload(entry, chain_id, address)

    try:
        return asyncio.run(run())
    except UpstreamError as exc:  # pragma: no cover - network dependent
        pytest.skip(f"GoPlus unavailable: {exc.code} {exc.detail}")


def test_usdc_on_base_is_not_a_honeypot():
    payload = lookup("8453", USDC_BASE)
    assert payload["is_honeypot"] is False
    assert payload["is_open_source"] is True
    assert payload["chain_name"] == "Base"
    assert payload["token_symbol"] == "USDC"


def test_usdc_on_base_has_no_gas_taxes():
    payload = lookup("8453", USDC_BASE)
    assert payload["buy_tax"] in (None, 0.0) or payload["buy_tax"] < 0.01
    assert payload["sell_tax"] in (None, 0.0) or payload["sell_tax"] < 0.01


def test_weth_on_ethereum_is_a_clean_contract():
    payload = lookup("1", WETH_MAINNET)
    assert payload["is_honeypot"] is False
    assert payload["hidden_owner"] is False
    assert payload["risk_level"] in {"low", "medium"}


def test_holder_data_is_present_and_percentages_are_fractions():
    payload = lookup("8453", USDC_BASE)
    holders = payload["top_holders"]
    assert holders, "expected at least one holder row"
    for row in holders:
        assert row["percent"] is None or 0.0 <= row["percent"] <= 100.0


def test_an_address_without_a_contract_returns_no_data():
    async def run() -> object:
        client = GoPlusClient()
        try:
            address = normalize_address("0x" + "0" * 40)
            return await client.token_security("8453", address)
        finally:
            await client.aclose()

    try:
        assert asyncio.run(run()) is None
    except UpstreamError as exc:  # pragma: no cover - network dependent
        pytest.skip(f"GoPlus unavailable: {exc.code} {exc.detail}")


def test_a_chain_the_provider_does_not_know_is_reported_as_unsupported():
    async def run() -> None:
        client = GoPlusClient()
        try:
            await client.token_security("999999", USDC_BASE)
        finally:
            await client.aclose()

    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(run())
    code = excinfo.value.code
    if code == "rate_limited":  # pragma: no cover - shared public quota
        pytest.skip("GoPlus throttled the test run")
    assert code in {"unsupported_chain", "bad_payload", "not_found"}
