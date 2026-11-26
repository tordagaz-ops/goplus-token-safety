"""GoPlus token-security client plus the risk model.

Two things matter here and they are easy to get wrong.

**Missing is not safe.** GoPlus omits fields it has no data for, and the JSON
comes back as ``null``. Reporting those as ``false`` would tell a model a token
is safe when nobody checked. They are returned as ``null`` and listed in
``unknown_fields``.

**Capability is not malice.** Flags such as ``is_mintable``,
``transfer_pausable`` or ``is_blacklisted`` describe what a contract *can* do.
USDT has all of them and is not a scam. Only concrete danger signals move the
risk level; the rest are reported for context.
"""

from __future__ import annotations

import re
from typing import Any

from .chains import chain_name
from .core import HttpClient, TTLCache, UpstreamError, round_or_none

__all__ = [
    "AddressFormatError",
    "GoPlusClient",
    "assess_risk",
    "build_payload",
    "normalize_address",
]

BASE_URL = "https://api.gopluslabs.io"
CACHE_TTL = 300.0

#: A tax at or above this fraction (10%) is treated as a serious warning.
HIGH_TAX_THRESHOLD = 0.10

_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")

_TRUE_TOKENS = frozenset({"1", "true", "yes", "y"})
_FALSE_TOKENS = frozenset({"0", "false", "no", "n"})

_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "info": 3}
_RATING_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}

#: Fields whose absence changes the verdict, so they are surfaced explicitly.
TRACKED_FIELDS = (
    "is_honeypot",
    "buy_tax",
    "sell_tax",
    "is_mintable",
    "is_proxy",
    "hidden_owner",
    "is_open_source",
    "cannot_sell_all",
)


class AddressFormatError(Exception):
    """Raised for an empty or malformed contract address."""

    def __init__(self, code: str, address: str = "") -> None:
        super().__init__(code)
        self.code = code  # "empty" | "invalid"
        self.address = address


def normalize_address(raw: str | None) -> str:
    """Validate an EVM contract address and return it lower-cased."""
    if raw is None:
        raise AddressFormatError("empty")
    text = str(raw).strip()
    if not text:
        raise AddressFormatError("empty")
    if not _ADDRESS_RE.match(text):
        raise AddressFormatError("invalid", text)
    return text.lower()


# --------------------------------------------------------------------- parsing


def as_bool(value: Any) -> bool | None:
    """``"1"``/``"0"`` and friends to ``bool``; anything unknown becomes ``None``."""
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if text in _TRUE_TOKENS:
        return True
    if text in _FALSE_TOKENS:
        return False
    return None


def as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def as_int(value: Any) -> int | None:
    number = as_float(value)
    return int(number) if number is not None else None


def as_tax(value: Any) -> float | None:
    """Return a tax as a fraction (0.05 = 5%).

    GoPlus reports fractions. A value above 1 can only be a percentage, so it is
    normalised defensively rather than turning a 5% tax into 500%.
    """
    number = as_float(value)
    if number is None:
        return None
    return number / 100.0 if number > 1.0 else number


# ------------------------------------------------------------------ risk model


def assess_risk(entry: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Return ``(risk_level, warnings)`` for one GoPlus token entry.

    Only danger signals raise the level; capability flags are reported elsewhere.
    """
    warnings: list[dict[str, Any]] = []
    level = "low"

    def raise_to(candidate: str) -> None:
        nonlocal level
        if _RATING_ORDER[candidate] > _RATING_ORDER[level]:
            level = candidate

    def add(code: str, severity: str, **params: Any) -> None:
        warnings.append({"code": code, "severity": severity, "params": params})

    if as_bool(entry.get("is_honeypot")) is True:
        add("honeypot", "critical")
        raise_to("critical")
    if as_bool(entry.get("cannot_sell_all")) is True:
        add("cannot_sell_all", "critical")
        raise_to("critical")

    if as_bool(entry.get("cannot_buy")) is True:
        add("cannot_buy", "high")
        raise_to("high")
    if as_bool(entry.get("hidden_owner")) is True:
        add("hidden_owner", "high")
        raise_to("high")
    if as_bool(entry.get("selfdestruct")) is True:
        add("selfdestruct", "high")
        raise_to("high")

    buy_tax = as_tax(entry.get("buy_tax"))
    if buy_tax is not None and buy_tax >= HIGH_TAX_THRESHOLD:
        add("high_buy_tax", "high", pct=round(buy_tax * 100, 2))
        raise_to("high")

    sell_tax = as_tax(entry.get("sell_tax"))
    if sell_tax is not None and sell_tax >= HIGH_TAX_THRESHOLD:
        add("high_sell_tax", "high", pct=round(sell_tax * 100, 2))
        raise_to("high")

    if as_bool(entry.get("is_open_source")) is False:
        add("not_open_source", "medium")
        raise_to("medium")
    if as_bool(entry.get("is_in_dex")) is False:
        add("not_in_dex", "medium")
        raise_to("medium")
    if as_bool(entry.get("honeypot_with_same_creator")) is True:
        add("honeypot_creator", "medium")
        raise_to("medium")

    warnings.sort(key=lambda item: _SEVERITY_ORDER.get(item["severity"], 9))
    return level, warnings


def _top_holders(entry: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
    rows = entry.get("holders") or []
    if not isinstance(rows, list):
        return []
    parsed: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        fraction = as_float(row.get("percent"))
        parsed.append(
            {
                "address": row.get("address"),
                "percent": round(fraction * 100, 4) if fraction is not None else None,
                "is_locked": as_bool(row.get("is_locked")),
            }
        )
    parsed.sort(key=lambda item: item["percent"] or 0.0, reverse=True)
    return parsed[:limit]


def build_payload(
    entry: dict[str, Any], chain_id: str, address: str
) -> dict[str, Any]:
    """Flatten a raw GoPlus entry into the response shape the tools return."""
    buy_tax = as_tax(entry.get("buy_tax"))
    sell_tax = as_tax(entry.get("sell_tax"))
    risk_level, warnings = assess_risk(entry)

    payload: dict[str, Any] = {
        "chain_id": str(chain_id),
        "chain_name": chain_name(chain_id),
        "token_address": address,
        "token_name": entry.get("token_name"),
        "token_symbol": entry.get("token_symbol"),
        "risk_level": risk_level,
        # Required by the tool contract: "1"/"0" normalised to real booleans.
        "is_honeypot": as_bool(entry.get("is_honeypot")),
        "buy_tax": round_or_none(buy_tax, 6),
        "sell_tax": round_or_none(sell_tax, 6),
        "buy_tax_pct": round_or_none(buy_tax * 100, 3) if buy_tax is not None else None,
        "sell_tax_pct": round_or_none(sell_tax * 100, 3) if sell_tax is not None else None,
        "is_mintable": as_bool(entry.get("is_mintable")),
        "is_proxy": as_bool(entry.get("is_proxy")),
        "hidden_owner": as_bool(entry.get("hidden_owner")),
        # Context: what the contract is technically able to do.
        "is_open_source": as_bool(entry.get("is_open_source")),
        "cannot_sell_all": as_bool(entry.get("cannot_sell_all")),
        "cannot_buy": as_bool(entry.get("cannot_buy")),
        "transfer_pausable": as_bool(entry.get("transfer_pausable")),
        "is_blacklisted": as_bool(entry.get("is_blacklisted")),
        "is_anti_whale": as_bool(entry.get("is_anti_whale")),
        "selfdestruct": as_bool(entry.get("selfdestruct")),
        "slippage_modifiable": as_bool(entry.get("slippage_modifiable")),
        "owner_change_balance": as_bool(entry.get("owner_change_balance")),
        "is_in_dex": as_bool(entry.get("is_in_dex")),
        "owner_address": entry.get("owner_address") or None,
        "creator_address": entry.get("creator_address") or None,
        "holder_count": as_int(entry.get("holder_count")),
        "top_holders": _top_holders(entry),
        "warnings": warnings,
        "source": "goplus",
    }

    # Fields the provider did not report. Absence is not a clean bill of health,
    # so it is stated explicitly instead of being silently rendered as false.
    payload["unknown_fields"] = [
        name for name in TRACKED_FIELDS if payload.get(name) is None
    ]
    return payload


class GoPlusClient:
    """Cached client for ``/api/v1/token_security/<chain>``."""

    def __init__(self, http: HttpClient | None = None) -> None:
        self._http = http or HttpClient(BASE_URL, timeout=15.0)
        self._cache = TTLCache()

    async def aclose(self) -> None:
        """Release the underlying connection pool."""
        await self._http.aclose()

    async def token_security(self, chain_id: str, address: str) -> dict[str, Any] | None:
        """Return the raw entry for one token, or ``None`` when GoPlus knows nothing."""

        async def _load() -> dict[str, Any] | None:
            payload = await self._http.get_json(
                f"/api/v1/token_security/{chain_id}",
                {"contract_addresses": address},
                attempts=2,
            )
            if not isinstance(payload, dict):
                raise UpstreamError("bad_payload", "unexpected payload type")
            code = payload.get("code")
            message = str(payload.get("message") or "")[:200]
            if code == 4029:
                raise UpstreamError("rate_limited", message, status=429, retriable=True)
            if code == 2022:
                raise UpstreamError("unsupported_chain", message, status=400)
            if code not in (1, None):
                raise UpstreamError("upstream_rejected", f"code={code} {message}")

            result = payload.get("result")
            if not isinstance(result, dict) or not result:
                return None
            entry = result.get(address) or result.get(address.lower())
            if entry is None:
                # Provider may echo a checksummed key; fall back to the sole entry.
                entries = [value for value in result.values() if isinstance(value, dict)]
                entry = entries[0] if entries else None
            return entry

        return await self._cache.get_or_set(
            f"token:{chain_id}:{address}", CACHE_TTL, _load
        )
