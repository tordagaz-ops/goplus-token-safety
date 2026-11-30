# GoPlus Token Safety — MCP server

[![MCP](https://img.shields.io/badge/MCP-compatible-1f6feb)](https://modelcontextprotocol.io)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![ci](https://github.com/tordagaz-ops/goplus-token-safety/actions/workflows/ci.yml/badge.svg)](https://github.com/tordagaz-ops/goplus-token-safety/actions/workflows/ci.yml)

Ask your AI assistant "is this token a honeypot?" and get a real answer.

This server wraps the [GoPlus](https://gopluslabs.io) token-security API and
exposes it as two read-only MCP tools. It answers the questions that actually
decide whether a swap is safe: can buyers sell afterwards, how much tax is
taken, can the owner mint or freeze balances, and who holds the supply.

No API key. No account. 13 EVM chains.

**Languages:** English · [Español](README.es.md) · [Русский](README.ru.md)

---

## Why this exists

An LLM cannot check a contract on its own — it will guess, or trust the token
name. GoPlus already maintains the honeypot and tax detectors used across the
industry, but its raw JSON is hostile to language models: flags arrive as the
strings `"1"` and `"0"`, taxes as fractions of one, missing data as `null`, and
capability flags sit next to danger flags with no distinction between them.

This server turns that into a small, honest payload:

- `"1"` / `"0"` become real booleans
- taxes are reported both as a fraction and as a percentage
- **absent data is reported as absent**, never silently as "safe"
- a `risk_level` that separates *danger* (honeypot, blocked sells, hidden owner)
  from *capability* (mintable, pausable, proxy) — a mintable token is not
  automatically malicious, and saying so would be a lie

## Tools

### `check_token_safety`

| Argument | Type | Default | Description |
| --- | --- | --- | --- |
| `token_address` | string | — | Contract address, `0x` + 40 hex characters |
| `chain_id` | string | `"1"` | Numeric chain id or an alias such as `base`, `bsc`, `arbitrum` |

Returns:

```json
{
  "chain_id": "8453",
  "chain_name": "Base",
  "token_address": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
  "token_name": "USD Coin",
  "token_symbol": "USDC",
  "is_honeypot": false,
  "cannot_sell_all": false,
  "cannot_buy": false,
  "buy_tax": 0.0,
  "sell_tax": 0.0,
  "buy_tax_pct": 0.0,
  "sell_tax_pct": 0.0,
  "is_mintable": true,
  "is_proxy": true,
  "hidden_owner": false,
  "is_open_source": true,
  "holder_count": 1234567,
  "top_holders": [
    { "address": "0x...", "percent": 12.5, "is_locked": true }
  ],
  "risk_level": "low",
  "warnings": [],
  "unknown_fields": [],
  "checked_at": "2026-01-01T00:00:00Z",
  "source": "goplus"
}
```

Field notes:

- `buy_tax` / `sell_tax` — fraction of the transfer taken as tax (`0.05` = 5%).
  `*_pct` carries the same number already multiplied by 100.
- `risk_level` — `low`, `medium`, `high` or `critical`. Only danger signals
  move it. A token that is mintable but otherwise normal stays `low`.
- `warnings` — machine-readable codes with a localized `message`, e.g.
  `{"code": "high_sell_tax", "severity": "high", "params": {"pct": 99.0}}`.
  Sorted by severity, most serious first.
- `unknown_fields` — fields the provider did not report for this contract.
  `null` in a field plus its name here means *unknown*, not *false*.
- `top_holders` — up to five largest holders, `percent` as 0–100.

### `list_supported_chains`

Returns the 13 supported chains with their aliases, so a model can pick a valid
`chain_id` instead of inventing one.

## Supported chains

| Chain id | Chain | Common aliases |
| --- | --- | --- |
| `1` | Ethereum | `eth`, `mainnet`, `erc20` |
| `10` | Optimism | `op`, `optimism` |
| `25` | Cronos | `cro` |
| `56` | BNB Chain | `bsc`, `bnb`, `bep20` |
| `100` | Gnosis | `xdai` |
| `137` | Polygon | `matic`, `polygon-pos` |
| `250` | Fantom | `ftm` |
| `324` | zkSync Era | `zksync` |
| `5000` | Mantle | `mnt` |
| `8453` | Base | `base` |
| `42161` | Arbitrum One | `arb`, `arbitrum` |
| `43114` | Avalanche | `avax`, `avalanche-c` |
| `59144` | Linea | `linea` |

Aliases are matched case-insensitively and ignore spaces, dashes and
underscores.

## Install

```bash
pip install git+https://github.com/tordagaz-ops/goplus-token-safety
```

or, from a clone:

```bash
git clone https://github.com/tordagaz-ops/goplus-token-safety
cd goplus-token-safety
pip install .
```

## Connect it

### Claude Desktop / Claude Code

```json
{
  "mcpServers": {
    "goplus-token-safety": {
      "command": "python",
      "args": ["-m", "mcp_goplus_safety"],
      "env": { "MCP_LOCALE": "en" }
    }
  }
}
```

### Where it is published

- [Glama](https://glama.ai/mcp/servers/tordagaz-ops/goplus-token-safety) — indexed, with a generated page.
- Smithery and MCPize — not published yet. The `npx @smithery/cli` line will appear here
  as soon as they are; until then use the commands below.

### HTTP transport

```bash
MCP_TRANSPORT=http MCP_HOST=0.0.0.0 MCP_PORT=8000 python -m mcp_goplus_safety
# endpoint: http://localhost:8000/mcp
```

### Docker

```bash
docker build -t goplus-token-safety .
docker run -i --rm goplus-token-safety
```

## Example conversation

> **You:** Is `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` safe to buy on Base?
>
> **Assistant:** *(calls `check_token_safety` with `chain_id: "base"`)*
> That is USDC. No honeypot, no buy or sell tax, source verified. It is marked
> mintable and upgradeable — normal for a fiat-backed stablecoin, but it means
> the issuer can change behaviour. Overall risk: low.

> **You:** And `0x...deadbeef` on BSC?
>
> **Assistant:** Honeypot. `cannot_sell_all` is true and the sell tax is 99%:
> tokens can be bought and never sold. Risk: critical.

## Errors

Every failure comes back as data, never as an exception or a stack trace:

```json
{ "error": "invalid_address", "message": "…", "input": "0x123" }
```

| `error` | Meaning | What to do |
| --- | --- | --- |
| `empty_address` | No address supplied | Ask for the contract address |
| `invalid_address` | Not `0x` + 40 hex characters | Re-read the address |
| `unsupported_chain` | Unknown chain id or alias | Call `list_supported_chains` |
| `not_found` | Provider has no record of this contract | Check the address and chain |
| `rate_limited` | GoPlus throttled us (no key, shared quota) | Wait a few seconds and retry |
| `timeout` | Upstream did not answer in time | Retry |
| `network_error` | Connection failed | Retry |
| `upstream_unavailable` | GoPlus returned 5xx after retries | Retry later |
| `upstream_rejected` | GoPlus rejected the request | Check the arguments |
| `bad_payload` | Unexpected response shape | Report it as a bug |

## Behaviour and limits

- **Caching.** Successful lookups are cached for 5 minutes and concurrent
  requests for the same token share one upstream call.
- **Retries.** 408/425/429/5xx are retried with jittered backoff, honouring
  `Retry-After`. Other 4xx are not retried.
- **Rate limits.** The public GoPlus endpoint has no key and throttles aggressive
  use; expect `rate_limited` if you sweep hundreds of tokens in a row.
- **Coverage.** GoPlus returns data for contracts it has indexed. A brand-new
  or self-deployed token may come back `not_found` — that is not a safety
  verdict either way.
- **Read-only.** No wallet, no key, no signing, no state on your machine.

## Languages

Set `MCP_LOCALE` to `en`, `es` or `ru`. It controls tool titles, descriptions,
parameter text and every error message. Default is English; when `MCP_LOCALE` is
unset the server falls back to `LANGUAGE` / `LANG`, then to English.

## Development

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows; source .venv/bin/activate elsewhere
pip install -e ".[dev]"

pytest -m "not live and not e2e"   # unit: pure logic, mocked upstream
pytest -m e2e                      # end-to-end: real stdio process, real protocol
pytest -m live                     # live: hits the real GoPlus API
pytest                             # everything
```

Layout:

```
src/mcp_goplus_safety/
  server.py   FastMCP wiring, tool signatures, error mapping
  goplus.py   normalisation, risk model, cached client
  chains.py   chain ids and aliases
  i18n.py     en / es / ru strings
  core.py     HTTP client with retries, TTL cache, locale plumbing
```

The three test layers are deliberately separate: unit tests prove the parsing
and risk model, end-to-end tests prove the published entry point speaks the MCP
protocol, and live tests prove the upstream contract still holds.

## Attribution

Security data by [GoPlus Security](https://gopluslabs.io). This project is an
independent wrapper and is not affiliated with GoPlus. Data is provided as-is;
it is a signal, not financial advice, and it cannot protect you from a rug pull
that has not happened yet.

## Free, and donations welcome

This server is free: every tool can be called without payment, registration or
an API key. If it saves you time or money, you can send a donation -- it goes
straight to the developer, with no platform in between.

| Network | Asset | Address |
| --- | --- | --- |
| Base | USDC / ETH | `0x832e9e0FC60c35A07cf80846A9eD27aa7cb4F637` |
| Ethereum | ETH | `0x832e9e0FC60c35A07cf80846A9eD27aa7cb4F637` |

Nothing in the code is gated on donations: no telemetry, no licence check, no
expiring demo. The whole source is MIT-licensed.

## Related

Same market, wider view: **[FundingScope](https://fundingscope.45.15.176.8.nip.io/tools)** is a hosted MCP server for the paid
half of the picture — cross-exchange funding spreads ranked by annualised yield, perp-vs-spot
basis, open interest, book-walk VWAP slippage for a given notional, token safety and Bank of
Russia rates, all behind one endpoint with a free trial key. This server stays free, standalone
and needs no key; that one is for when a single call has to answer the whole question.

## License

MIT — see [LICENSE](LICENSE).
