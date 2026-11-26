"""Chain ids accepted by the GoPlus token-security endpoint.

Only ids verified against the live API are listed; anything else the caller
passes as a bare number is still forwarded, and the provider's own rejection
becomes a clear ``unsupported_chain`` error.
"""

from __future__ import annotations

__all__ = ["ALIASES", "CHAINS", "chain_name", "resolve_chain", "supported_chains"]

# Verified by probing api.gopluslabs.io/api/v1/token_security/<id>.
CHAINS: dict[str, str] = {
    "1": "Ethereum",
    "10": "Optimism",
    "25": "Cronos",
    "56": "BNB Chain",
    "100": "Gnosis",
    "137": "Polygon",
    "250": "Fantom",
    "324": "zkSync Era",
    "5000": "Mantle",
    "8453": "Base",
    "42161": "Arbitrum One",
    "43114": "Avalanche",
    "59144": "Linea",
}

ALIASES: dict[str, str] = {
    "ethereum": "1",
    "eth": "1",
    "mainnet": "1",
    "erc20": "1",
    "optimism": "10",
    "op": "10",
    "cronos": "25",
    "cro": "25",
    "bsc": "56",
    "bnb": "56",
    "binance": "56",
    "bnbchain": "56",
    "bep20": "56",
    "gnosis": "100",
    "xdai": "100",
    "polygon": "137",
    "matic": "137",
    "polygonpos": "137",
    "fantom": "250",
    "ftm": "250",
    "zksync": "324",
    "zksyncera": "324",
    "mantle": "5000",
    "mnt": "5000",
    "base": "8453",
    "basechain": "8453",
    "arbitrum": "42161",
    "arb": "42161",
    "arbitrumone": "42161",
    "avalanche": "43114",
    "avax": "43114",
    "avalanchec": "43114",
    "linea": "59144",
}


def _normalize_key(raw: str) -> str:
    return "".join(ch for ch in str(raw).strip().lower() if ch.isalnum())


def resolve_chain(raw: str | int | None) -> str | None:
    """Return a numeric chain id for an id or alias, or ``None`` if unrecognised."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.isdigit():
        return text
    key = _normalize_key(text)
    return ALIASES.get(key)


def chain_name(chain_id: str) -> str | None:
    return CHAINS.get(str(chain_id))


def supported_chains() -> list[dict[str, object]]:
    """Rows for the ``list_supported_chains`` tool, aliases included."""
    reverse: dict[str, list[str]] = {chain_id: [] for chain_id in CHAINS}
    for alias, chain_id in ALIASES.items():
        if chain_id in reverse:
            reverse[chain_id].append(alias)
    return [
        {
            "chain_id": chain_id,
            "name": name,
            "aliases": sorted(reverse[chain_id]),
        }
        for chain_id, name in CHAINS.items()
    ]
