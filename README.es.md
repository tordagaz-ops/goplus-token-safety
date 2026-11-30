# GoPlus Token Safety — servidor MCP

[![MCP](https://img.shields.io/badge/MCP-compatible-1f6feb)](https://modelcontextprotocol.io)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![ci](https://github.com/tordagaz-ops/goplus-token-safety/actions/workflows/ci.yml/badge.svg)](https://github.com/tordagaz-ops/goplus-token-safety/actions/workflows/ci.yml)

Pregúntale a tu asistente de IA «¿este token es un honeypot?» y obtén una
respuesta real, no una suposición.

Este servidor envuelve la API de seguridad de tokens de
[GoPlus](https://gopluslabs.io) y la expone como dos herramientas MCP de solo
lectura. Responde a las preguntas que de verdad deciden si un intercambio es
seguro: ¿podrá vender después quien compra?, ¿cuánto se lleva el impuesto?,
¿puede el propietario emitir más o congelar saldos?, ¿y quién concentra la
oferta?

Sin clave de API. Sin cuenta. 13 redes EVM.

**Idiomas:** [English](README.md) · Español · [Русский](README.ru.md)

---

## Por qué existe

Un modelo de lenguaje no puede verificar un contrato por sí mismo: adivinará o
se fiará del nombre del token. GoPlus ya mantiene los detectores de honeypots e
impuestos que usa la industria, pero su JSON en bruto es hostil para los
modelos: los indicadores llegan como cadenas `"1"` y `"0"`, los impuestos como
fracciones de uno, los datos ausentes como `null`, y los indicadores de
*capacidad* aparecen junto a los de *peligro* sin ninguna distinción.

Este servidor lo convierte en una respuesta pequeña y honesta:

- `"1"` / `"0"` pasan a ser booleanos reales;
- los impuestos se devuelven como fracción y como porcentaje;
- **los datos ausentes se informan como ausentes**, nunca como «seguro»;
- un `risk_level` que separa el *peligro* (honeypot, venta bloqueada, propietario
  oculto) de la *capacidad* (mintable, pausable, proxy): un token con emisión no
  es automáticamente malicioso, y decir lo contrario sería mentir.

## Herramientas

### `check_token_safety`

| Argumento | Tipo | Por defecto | Descripción |
| --- | --- | --- | --- |
| `token_address` | string | — | Dirección del contrato: `0x` + 40 caracteres hex |
| `chain_id` | string | `"1"` | Id numérico de la red o un alias: `base`, `bsc`, `arbitrum` |

Devuelve:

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

Notas sobre los campos:

- `buy_tax` / `sell_tax` — fracción de la transferencia que se lleva el impuesto
  (`0.05` = 5%). Los campos `*_pct` llevan el mismo número multiplicado por 100.
- `risk_level` — `low`, `medium`, `high` o `critical`. Solo las señales de
  peligro lo elevan. Un token con emisión pero por lo demás normal sigue en `low`.
- `warnings` — códigos legibles por máquina con un `message` localizado, por
  ejemplo `{"code": "high_sell_tax", "severity": "high", "params": {"pct": 99.0}}`.
  Ordenados por gravedad, lo más serio primero.
- `unknown_fields` — campos que el proveedor no informó para este contrato.
  `null` en un campo más su nombre aquí significa *desconocido*, no *falso*.
- `top_holders` — hasta cinco mayores tenedores, `percent` entre 0 y 100.

### `list_supported_chains`

Devuelve las 13 redes admitidas con sus alias, para que el modelo elija un
`chain_id` válido en lugar de inventarlo.

## Redes admitidas

| Id de red | Red | Alias frecuentes |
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

Los alias se comparan sin distinguir mayúsculas y ignorando espacios, guiones y
guiones bajos.

## Instalación

```bash
pip install git+https://github.com/tordagaz-ops/goplus-token-safety
```

o desde un clon:

```bash
git clone https://github.com/tordagaz-ops/goplus-token-safety
cd goplus-token-safety
pip install .
```

## Conexión

### Claude Desktop / Claude Code

```json
{
  "mcpServers": {
    "goplus-token-safety": {
      "command": "python",
      "args": ["-m", "mcp_goplus_safety"],
      "env": { "MCP_LOCALE": "es" }
    }
  }
}
```

### Dónde está publicado

- [Glama](https://glama.ai/mcp/servers/tordagaz-ops/goplus-token-safety) — indexado, con su propia página.
- Smithery y MCPize — todavía no está publicado. La línea `npx @smithery/cli` aparecerá aquí
  en cuanto lo esté; mientras tanto use los comandos de abajo.

### Transporte HTTP

```bash
MCP_TRANSPORT=http MCP_HOST=0.0.0.0 MCP_PORT=8000 python -m mcp_goplus_safety
# endpoint: http://localhost:8000/mcp
```

### Docker

```bash
docker build -t goplus-token-safety .
docker run -i --rm goplus-token-safety
```

## Conversación de ejemplo

> **Tú:** ¿Es seguro comprar `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` en
> Base?
>
> **Asistente:** *(llama a `check_token_safety` con `chain_id: "base"`)*
> Es USDC. Sin honeypot, sin impuesto de compra ni de venta, código fuente
> verificado. Está marcado como emisible y actualizable: normal en una stablecoin
> con respaldo fiat, pero significa que el emisor puede cambiar el
> comportamiento. Riesgo global: bajo.

> **Tú:** ¿Y `0x...deadbeef` en BSC?
>
> **Asistente:** Honeypot. `cannot_sell_all` es verdadero y el impuesto de venta
> es del 99%: se puede comprar y nunca vender. Riesgo: crítico.

## Errores

Cualquier fallo vuelve como datos, nunca como excepción ni traza de pila:

```json
{ "error": "invalid_address", "message": "…", "input": "0x123" }
```

| `error` | Significado | Qué hacer |
| --- | --- | --- |
| `empty_address` | No se envió ninguna dirección | Pedir la dirección del contrato |
| `invalid_address` | No es `0x` + 40 caracteres hex | Volver a leer la dirección |
| `unsupported_chain` | Id o alias de red desconocido | Llamar a `list_supported_chains` |
| `not_found` | El proveedor no tiene registro del contrato | Comprobar dirección y red |
| `rate_limited` | GoPlus limitó la frecuencia (sin clave, cuota compartida) | Esperar unos segundos y reintentar |
| `timeout` | El proveedor no respondió a tiempo | Reintentar |
| `network_error` | Falló la conexión | Reintentar |
| `upstream_unavailable` | GoPlus devolvió 5xx tras los reintentos | Reintentar más tarde |
| `upstream_rejected` | GoPlus rechazó la petición | Revisar los argumentos |
| `bad_payload` | Estructura de respuesta inesperada | Informarlo como error |

## Comportamiento y límites

- **Caché.** Las consultas correctas se guardan 5 minutos y las peticiones
  simultáneas del mismo token comparten una sola llamada al proveedor.
- **Reintentos.** Los códigos 408/425/429/5xx se reintentan con espera
  aleatoria y respetando `Retry-After`. El resto de 4xx no se reintenta.
- **Límites de frecuencia.** El endpoint público de GoPlus no usa clave y limita
  el uso agresivo: si recorres cientos de tokens seguidos, espera
  `rate_limited`.
- **Cobertura.** GoPlus devuelve datos de los contratos que ha indexado. Un token
  recién creado puede responder `not_found`, lo que no es un veredicto de
  seguridad en ningún sentido.
- **Solo lectura.** Sin cartera, sin claves, sin firma, sin estado en tu equipo.

## Idiomas

Configura `MCP_LOCALE` como `en`, `es` o `ru`. Controla los títulos de las
herramientas, las descripciones, el texto de los parámetros y todos los mensajes
de error. Por defecto es inglés; si `MCP_LOCALE` no está definido, el servidor
mira `LANGUAGE` / `LANG` y luego vuelve al inglés.

## Desarrollo

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows; en otros sistemas source .venv/bin/activate
pip install -e ".[dev]"

pytest -m "not live and not e2e"   # unitarios: lógica pura, proveedor simulado
pytest -m e2e                      # extremo a extremo: proceso stdio real
pytest -m live                     # en vivo: API real de GoPlus
pytest                             # todo
```

Estructura:

```
src/mcp_goplus_safety/
  server.py   conexión FastMCP, firmas de herramientas, mapeo de errores
  goplus.py   normalización, modelo de riesgo, cliente con caché
  chains.py   ids de red y alias
  i18n.py     cadenas en / es / ru
  core.py     cliente HTTP con reintentos, caché TTL, localización
```

Las tres capas de pruebas están separadas a propósito: las unitarias demuestran
el análisis y el modelo de riesgo, las e2e que el punto de entrada publicado
habla MCP, y las live que el contrato del proveedor sigue vigente.

## Atribución

Datos de seguridad de [GoPlus Security](https://gopluslabs.io). Este proyecto es
un envoltorio independiente y no está afiliado a GoPlus. Los datos se ofrecen
«tal cual»; son una señal, no asesoramiento financiero, y no te protegerán de un
rug pull que aún no ha ocurrido.

## Gratis, y se agradecen las donaciones

Este servidor es gratuito: todas las herramientas se pueden llamar sin pago, sin
registro y sin clave de API. Si te ahorra tiempo o dinero, puedes enviar una
donación -- llega directamente al desarrollador, sin plataforma de por medio.

| Red | Activo | Dirección |
| --- | --- | --- |
| Base | USDC / ETH | `0x832e9e0FC60c35A07cf80846A9eD27aa7cb4F637` |
| Ethereum | ETH | `0x832e9e0FC60c35A07cf80846A9eD27aa7cb4F637` |

Nada en el código depende de las donaciones: sin telemetría, sin comprobación de
licencia, sin demo que caduque. Todo el código está bajo licencia MIT.

## Relacionado

El mismo mercado, con más alcance: **[FundingScope](https://fundingscope.45.15.176.8.nip.io/tools)** es un servidor MCP alojado para
la otra mitad de la imagen — diferenciales de financiación entre exchanges ordenados por
rentabilidad anualizada, base del perpetuo frente al spot, interés abierto, deslizamiento VWAP
sobre el libro real para un nocional dado, seguridad de tokens y tasas del Banco de Rusia, todo
en un solo endpoint con clave de prueba gratuita. Este servidor sigue siendo gratuito,
autónomo y sin clave; aquel es para cuando una sola llamada debe responder la pregunta completa.

## Licencia

MIT — ver [LICENSE](LICENSE).
