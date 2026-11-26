"""Localization: English (default), Spanish, Russian.

The active language is resolved at start-up from, in order:
``MCP_LOCALE``, ``LANGUAGE``, ``LANG``. Anything unsupported falls back to
English, so the server never fails because of a locale.
"""

from __future__ import annotations

import os
import re
from typing import Iterable

__all__ = ["DEFAULT_LOCALE", "SUPPORTED_LOCALES", "Locale", "detect_locale"]

DEFAULT_LOCALE = "en"
SUPPORTED_LOCALES = ("en", "es", "ru")

MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "server.instructions": (
            "Token safety checks for EVM contract addresses, powered by GoPlus. "
            "check_token_safety reports whether a token is a honeypot, what taxes "
            "it takes on buy and sell, and which dangerous powers its contract "
            "keeps. Call list_supported_chains when unsure which chain id to use. "
            "Public API, no key required. Flags such as is_mintable describe what "
            "a contract is capable of, not proof of fraud."
        ),
        "tool.check_token_safety.title": "Check token safety",
        "tool.check_token_safety.description": (
            "Inspect a token contract and return a risk verdict: honeypot status, "
            "buy and sell tax, whether the owner can mint, pause or blacklist, "
            "hidden owner, proxy contract, open-source status, holder "
            "concentration, and a list of concrete warnings with severities. "
            "Fields the provider does not return are null and are listed in "
            "unknown_fields: treat those as unknown, never as safe. "
            "Example: chain_id='8453', "
            "token_address='0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913'."
        ),
        "tool.list_supported_chains.title": "List supported chains",
        "tool.list_supported_chains.description": (
            "List every chain id this server can query, with its name and the "
            "aliases it accepts (for example 'base' or '8453'). Use it when you "
            "are not sure which chain_id to pass."
        ),
        "param.chain_id": (
            "Chain id or alias: '1' or 'ethereum', '56' or 'bsc', "
            "'8453' or 'base', '42161' or 'arbitrum'."
        ),
        "param.token_address": (
            "Token contract address: 0x followed by 40 hexadecimal characters."
        ),
        "err.empty_address": (
            "Token address is empty. Pass a contract address such as "
            "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913."
        ),
        "err.invalid_address": (
            "'{address}' is not a valid EVM contract address. Expected 0x followed "
            "by 40 hexadecimal characters."
        ),
        "err.unsupported_chain": (
            "Chain '{chain}' is not supported by the token-security provider. "
            "Call list_supported_chains for the accepted ids."
        ),
        "err.not_found": (
            "No security data for {address} on chain {chain}. The address may not "
            "be a token contract, or the provider has no record of it."
        ),
        "err.rate_limited": (
            "The provider's public rate limit was reached. Wait about a minute, "
            "then retry."
        ),
        "err.timeout": "The upstream provider did not answer in time. Try again.",
        "err.network_error": "Network error while contacting the provider. Try again.",
        "err.upstream_unavailable": (
            "The provider is temporarily unavailable. Try again shortly."
        ),
        "err.upstream_rejected": "The provider rejected the request.",
        "err.bad_payload": "The provider returned an unexpected response format.",
        "warn.honeypot": "Honeypot: buyers can purchase but holders cannot sell.",
        "warn.cannot_sell_all": "The contract can block selling the entire balance.",
        "warn.cannot_buy": "The contract can block buying.",
        "warn.hidden_owner": (
            "The contract has a hidden owner that can still act on it."
        ),
        "warn.selfdestruct": (
            "The contract can self-destruct, wiping balances and logic."
        ),
        "warn.high_buy_tax": "Buy tax is {pct}% — punishing for entry.",
        "warn.high_sell_tax": "Sell tax is {pct}% — punishing for exit.",
        "warn.not_open_source": (
            "Contract source is not verified, so its behaviour cannot be audited."
        ),
        "warn.not_in_dex": (
            "No liquidity pool found: the token cannot be traded on a DEX."
        ),
        "warn.honeypot_creator": (
            "The creator has deployed honeypots before."
        ),
        "msg.unknown_fields": (
            "Not reported by the provider: {fields}. Treat these as unknown, not safe."
        ),
    },
    "es": {
        "server.instructions": (
            "Comprobaciones de seguridad de tokens para direcciones de contrato EVM, "
            "con GoPlus. check_token_safety indica si un token es un honeypot, qué "
            "impuestos cobra al comprar y al vender y qué poderes peligrosos "
            "conserva su contrato. Llama a list_supported_chains si no sabes qué "
            "chain id usar. API pública, sin clave. Indicadores como is_mintable "
            "describen lo que el contrato puede hacer, no una prueba de fraude."
        ),
        "tool.check_token_safety.title": "Comprobar seguridad del token",
        "tool.check_token_safety.description": (
            "Inspecciona el contrato de un token y devuelve un veredicto de riesgo: "
            "honeypot, impuesto de compra y venta, si el propietario puede acuñar, "
            "pausar o bloquear direcciones, propietario oculto, contrato proxy, "
            "código verificado, concentración de tenedores y una lista de avisos "
            "con su gravedad. Los campos que el proveedor no devuelve son null y "
            "aparecen en unknown_fields: trátalos como desconocidos, nunca como "
            "seguros. Ejemplo: chain_id='8453', "
            "token_address='0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913'."
        ),
        "tool.list_supported_chains.title": "Listar cadenas compatibles",
        "tool.list_supported_chains.description": (
            "Lista todas las cadenas que este servidor puede consultar, con su "
            "nombre y los alias aceptados (por ejemplo 'base' o '8453'). Úsala "
            "cuando no estés seguro de qué chain_id pasar."
        ),
        "param.chain_id": (
            "Id de cadena o alias: '1' o 'ethereum', '56' o 'bsc', "
            "'8453' o 'base', '42161' o 'arbitrum'."
        ),
        "param.token_address": (
            "Dirección del contrato del token: 0x seguido de 40 caracteres hexadecimales."
        ),
        "err.empty_address": (
            "La dirección está vacía. Indica un contrato como "
            "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913."
        ),
        "err.invalid_address": (
            "'{address}' no es una dirección de contrato EVM válida. Se espera 0x "
            "seguido de 40 caracteres hexadecimales."
        ),
        "err.unsupported_chain": (
            "El proveedor no admite la cadena '{chain}'. Llama a "
            "list_supported_chains para ver los ids válidos."
        ),
        "err.not_found": (
            "No hay datos de seguridad de {address} en la cadena {chain}. Puede que "
            "la dirección no sea un contrato de token o que el proveedor no la tenga."
        ),
        "err.rate_limited": (
            "Se alcanzó el límite público del proveedor. Espera un minuto y reintenta."
        ),
        "err.timeout": "El proveedor no respondió a tiempo. Inténtalo de nuevo.",
        "err.network_error": "Error de red al contactar con el proveedor. Inténtalo de nuevo.",
        "err.upstream_unavailable": (
            "El proveedor no está disponible temporalmente. Inténtalo en unos segundos."
        ),
        "err.upstream_rejected": "El proveedor rechazó la petición.",
        "err.bad_payload": "El proveedor devolvió un formato de respuesta inesperado.",
        "warn.honeypot": "Honeypot: se puede comprar pero los tenedores no pueden vender.",
        "warn.cannot_sell_all": "El contrato puede impedir vender el saldo completo.",
        "warn.cannot_buy": "El contrato puede impedir comprar.",
        "warn.hidden_owner": "El contrato tiene un propietario oculto que aún puede actuar.",
        "warn.selfdestruct": (
            "El contrato puede autodestruirse y borrar saldos y lógica."
        ),
        "warn.high_buy_tax": "El impuesto de compra es del {pct} %: muy penalizador.",
        "warn.high_sell_tax": "El impuesto de venta es del {pct} %: muy penalizador.",
        "warn.not_open_source": (
            "El código del contrato no está verificado, así que no puede auditarse."
        ),
        "warn.not_in_dex": (
            "No se encontró liquidez: el token no puede negociarse en un DEX."
        ),
        "warn.honeypot_creator": "El creador ya ha desplegado honeypots anteriormente.",
        "msg.unknown_fields": (
            "El proveedor no informa de: {fields}. Trátalos como desconocidos, no como seguros."
        ),
    },
    "ru": {
        "server.instructions": (
            "Проверка безопасности токенов по адресу контракта в сетях EVM на данных "
            "GoPlus. check_token_safety показывает, является ли токен honeypot, "
            "какие налоги берутся при покупке и продаже и какие опасные "
            "возможности остались у контракта. Если непонятно, какой chain id "
            "передать, вызовите list_supported_chains. Публичный API, ключ не "
            "нужен. Флаги вроде is_mintable описывают возможности контракта, "
            "а не доказывают мошенничество."
        ),
        "tool.check_token_safety.title": "Проверить безопасность токена",
        "tool.check_token_safety.description": (
            "Проверяет контракт токена и возвращает вердикт по риску: honeypot, "
            "налог на покупку и продажу, может ли владелец печатать токены, "
            "приостанавливать переводы или вносить адреса в чёрный список, "
            "скрытый владелец, прокси-контракт, открытость исходников, "
            "концентрацию держателей и список конкретных предупреждений с "
            "уровнем важности. Поля, которые провайдер не вернул, равны null и "
            "перечислены в unknown_fields: считайте их неизвестными, а не "
            "безопасными. Пример: chain_id='8453', "
            "token_address='0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913'."
        ),
        "tool.list_supported_chains.title": "Список поддерживаемых сетей",
        "tool.list_supported_chains.description": (
            "Возвращает все сети, которые сервер умеет опрашивать, с названиями и "
            "принимаемыми псевдонимами (например 'base' или '8453'). Используйте, "
            "когда не уверены, какой chain_id передать."
        ),
        "param.chain_id": (
            "Идентификатор сети или псевдоним: '1' или 'ethereum', '56' или 'bsc', "
            "'8453' или 'base', '42161' или 'arbitrum'."
        ),
        "param.token_address": (
            "Адрес контракта токена: 0x и 40 шестнадцатеричных символов."
        ),
        "err.empty_address": (
            "Адрес токена пуст. Укажите адрес контракта, например "
            "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913."
        ),
        "err.invalid_address": (
            "'{address}' — не корректный адрес контракта EVM. Ожидается 0x и "
            "40 шестнадцатеричных символов."
        ),
        "err.unsupported_chain": (
            "Сеть '{chain}' не поддерживается провайдером. Вызовите "
            "list_supported_chains, чтобы увидеть допустимые идентификаторы."
        ),
        "err.not_found": (
            "Нет данных по безопасности для {address} в сети {chain}. Возможно, "
            "адрес не является контрактом токена или у провайдера нет записи."
        ),
        "err.rate_limited": (
            "Достигнут публичный лимит запросов провайдера. Подождите около минуты "
            "и повторите."
        ),
        "err.timeout": "Провайдер не ответил вовремя. Попробуйте ещё раз.",
        "err.network_error": "Сетевая ошибка при обращении к провайдеру. Попробуйте ещё раз.",
        "err.upstream_unavailable": (
            "Провайдер временно недоступен. Повторите попытку чуть позже."
        ),
        "err.upstream_rejected": "Провайдер отклонил запрос.",
        "err.bad_payload": "Провайдер вернул неожиданный формат ответа.",
        "warn.honeypot": "Honeypot: купить можно, но продать держатели не смогут.",
        "warn.cannot_sell_all": "Контракт может запретить продажу всего баланса.",
        "warn.cannot_buy": "Контракт может запретить покупку.",
        "warn.hidden_owner": "У контракта есть скрытый владелец, который может действовать.",
        "warn.selfdestruct": "Контракт может самоуничтожиться, стерев балансы и логику.",
        "warn.high_buy_tax": "Налог на покупку {pct}% — вход очень дорогой.",
        "warn.high_sell_tax": "Налог на продажу {pct}% — выход очень дорогой.",
        "warn.not_open_source": (
            "Исходники контракта не верифицированы, поведение нельзя проверить."
        ),
        "warn.not_in_dex": "Пул ликвидности не найден: токен нельзя продать на DEX.",
        "warn.honeypot_creator": "Создатель контракта уже выпускал honeypot-токены.",
        "msg.unknown_fields": (
            "Провайдер не сообщил: {fields}. Считайте эти поля неизвестными, "
            "а не безопасными."
        ),
    },
}

_LOCALE_RE = re.compile(r"^([a-z]{2,3})")


def detect_locale(candidates: Iterable[str | None] | None = None) -> str:
    """Resolve the requested locale, defaulting to English.

    Accepts values such as ``ru_RU.UTF-8``, ``es-419`` or ``EN`` and reduces
    them to a supported two-letter code.
    """
    if candidates is None:
        candidates = (
            os.getenv("MCP_LOCALE"),
            os.getenv("LANGUAGE"),
            os.getenv("LANG"),
        )
    for raw in candidates:
        if not raw:
            continue
        match = _LOCALE_RE.match(raw.strip().lower())
        if match and match.group(1) in SUPPORTED_LOCALES:
            return match.group(1)
    return DEFAULT_LOCALE


class Locale:
    """Lookup helper that never raises: falls back to English, then to the key."""

    def __init__(self, code: str | None = None) -> None:
        if code in SUPPORTED_LOCALES:
            self.code = code
        elif code:
            # An explicit, unsupported code falls back to detection (then English).
            self.code = detect_locale((code,))
        else:
            # No explicit choice: honour MCP_LOCALE / LANGUAGE / LANG.
            self.code = detect_locale()
        self._table = MESSAGES[self.code]
        self._fallback = MESSAGES[DEFAULT_LOCALE]

    def t(self, key: str, **kwargs: object) -> str:
        template = self._table.get(key) or self._fallback.get(key) or key
        if not kwargs:
            return template
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError):
            return template

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Locale({self.code!r})"
