"""Provider routing and credential-safe transport shared by research capabilities."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

from core import store
from core.config import CONFIG_DIR, read_yaml
from core.data import transport


class ProviderError(Exception):
    """Safe error code. Upstream bodies and raw exceptions stay inside the transport."""

    def __init__(self, code: str, retry_after: float | None = None):
        super().__init__(code)
        self.code, self.retry_after = code, retry_after


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    field: str
    value: JsonValue
    unit: str | None = None
    provider: str
    url: str | None = None
    reference: str | None = None
    observation: AwareDatetime | None = None
    period_end: str | None = None
    published: AwareDatetime | None = None
    available: AwareDatetime | None = None
    vintage: str | None = None
    fetched: AwareDatetime

    @property
    def id(self) -> str:
        payload = self.model_dump(mode="json", exclude={"fetched"})
        return "ev-" + digest(payload)[:16]


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled: bool = True
    timeout_s: float = Field(default=6, gt=0, le=30)
    retries: int = Field(default=1, ge=0, le=2)
    min_interval_s: float = Field(default=0, ge=0, le=5)
    ttl_s: int = Field(default=900, ge=0, le=86400)


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    domains: tuple[Literal["technical", "fundamental", "macro", "news"], ...] = ()


class DataConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    providers: dict[str, Policy]
    routes: dict[str, list[str]]
    profiles: dict[str, Profile]


def configuration() -> DataConfig:
    return DataConfig.model_validate(read_yaml(CONFIG_DIR / "data_providers.yaml"))


@dataclass(frozen=True)
class Adapter:
    id: str
    version: str
    capabilities: dict[str, tuple[str, ...]]
    credentials: tuple[str, ...] = ()
    historical: tuple[str, ...] = ()
    load: Callable | None = None
    accepts: Callable | None = None

    def configured(self) -> bool:
        return all(os.environ.get(key, "").strip() for key in self.credentials)


@lru_cache(maxsize=1)
def adapters() -> dict[str, Adapter]:
    from core.data import market, macro, news, sec

    return {a.id: a for a in (*market.ADAPTERS, *sec.ADAPTERS, *macro.ADAPTERS, *news.ADAPTERS)}


@dataclass
class Telemetry:
    status: str = "unobserved"
    observed_at: str | None = None
    cache: str = "unobserved"
    latency_ms: float | None = None


@dataclass
class _ProviderState:
    lock: threading.Lock = field(default_factory=threading.Lock)
    next_request: float = 0.0
    limited_until: float = 0.0
    telemetry: Telemetry = field(default_factory=Telemetry)


_states: dict[str, _ProviderState] = {}
_stripes = tuple(threading.RLock() for _ in range(97))


def _state(provider: str) -> _ProviderState:
    return _states.setdefault(provider, _ProviderState())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Router:
    def __init__(self, config: DataConfig | None = None):
        self.config = config or configuration()
        self.adapters = adapters()
        self._responses: dict[tuple, dict] = {}

    def eligible(self, capability: str, asset: str, *, historical: bool = False) -> list[Adapter]:
        return [
            adapter for name in self.config.routes.get(capability, ())
            if (adapter := self.adapters.get(name))
            and self.config.providers.get(name, Policy(enabled=False)).enabled
            and asset in adapter.capabilities.get(capability, ())
            and (not historical or capability in adapter.historical)
            and (transport().name != "live" or adapter.configured())
        ]

    def collect(self, capability: str, asset: str, *, cutoff: datetime | None = None,
                merge: bool = False, feed: str | None = None, **params) -> tuple[list[Evidence], dict[str, str]]:
        """Invoke ordered adapters. Market requests require explicit feed selection."""
        rows, errors = [], {}
        if capability == "bars" and feed is None:
            raise ValueError("market bars require an explicit feed")
        for adapter in self.eligible(capability, asset, historical=cutoff is not None):
            if (feed is not None and adapter.id != feed) or (adapter.accepts and not adapter.accepts(params)):
                continue
            try:
                batch = adapter.load(self, adapter.id, capability, asset, cutoff, **params)
                if cutoff is not None:
                    batch = [r for r in batch if r.available is not None and r.available <= cutoff
                             and (r.published is None or r.published <= cutoff)
                             and (r.observation is None or r.observation <= cutoff)]
                if batch:
                    rows.extend(batch)
                    if not merge:
                        break
                else:
                    errors[adapter.id] = "no_eligible_data"
            except ProviderError as exc:
                errors[adapter.id] = exc.code
            except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
                errors[adapter.id] = "invalid_upstream_data"
        if not rows and not errors:
            errors["routing"] = "no_configured_provider"
        return rows, errors

    def fetch(self, provider: str, request: dict, load: Callable, *, ttl_s: int | None = None) -> dict:
        """Cache raw data without request headers, credential values or exception strings."""
        policy = self.config.providers[provider]
        if not policy.enabled:
            raise ProviderError("disabled")
        current_transport = transport()
        offline = current_transport.name != "live"
        if not offline and not self.adapters[provider].configured():
            raise ProviderError("missing_credentials")
        key = f"provider:{provider}:{self.adapters[provider].version}:{digest(request)}"
        memo = (current_transport.name, id(current_transport), key)
        state = _state(provider)
        expiry = policy.ttl_s if ttl_s is None else ttl_s
        started = time.monotonic()
        with _stripes[int(digest(key)[:8], 16) % len(_stripes)]:
            if memo in self._responses:
                return self._responses[memo]
            if offline:
                try:
                    value = {"payload": load(), "fetched": utcnow().isoformat()}
                except (OSError, LookupError):
                    raise ProviderError("fixture_unavailable") from None
                self._responses[memo] = value
                return value
            hit = store.cache_get(key)
            if hit is not None:
                self._responses[memo] = hit
                state.telemetry = Telemetry("ok", hit["fetched"], "hit", 0.0)
                return hit
            status = "ok"
            try:
                for attempt in range(policy.retries + 1):
                    try:
                        with state.lock:
                            now = time.monotonic()
                            if now < state.limited_until:
                                raise ProviderError("rate_limited")
                            time.sleep(max(0, state.next_request - now))
                            state.next_request = time.monotonic() + policy.min_interval_s
                            try:
                                payload = load()
                            except ProviderError as exc:
                                if exc.code == "rate_limited":
                                    state.limited_until = time.monotonic() + (exc.retry_after or 60)
                                raise
                        value = {"payload": payload, "fetched": utcnow().isoformat()}
                        store.cache_set(key, value, expiry)
                        self._responses[memo] = value
                        return value
                    except ProviderError as exc:
                        if exc.code not in {"timeout", "connection", "upstream"} or attempt == policy.retries:
                            raise
                        time.sleep(0.25 * 2 ** attempt)
            except ProviderError as exc:
                status = exc.code
                raise
            finally:
                state.telemetry = Telemetry(status, utcnow().isoformat(), "miss",
                                            round((time.monotonic() - started) * 1000, 1))

    def http(self, provider: str, url: str, params: dict | None = None, *,
             headers: dict | None = None, secrets: dict[str, str] | None = None,
             ttl_s: int | None = None) -> dict:
        def load():
            live = transport().name == "live"
            private_params = {name: os.environ[var] for name, var in (secrets or {}).items()} if live else {}
            private_headers = {name: os.environ[var] for name, var in (headers or {}).items()} if live else {}
            try:
                text, doc = transport().provider_get(
                    url, {**(params or {}), **private_params}, private_headers,
                    self.config.providers[provider].timeout_s,
                )
            except ProviderError as exc:
                if provider == "alpaca" and exc.code == "forbidden":
                    raise ProviderError("entitlement_or_access_restricted") from None
                raise
            return doc if doc is not None else text

        return self.fetch(provider, {"url": url, "params": params}, load, ttl_s=ttl_s)

    def inventory(self) -> list[dict]:
        result = []
        for name, policy in self.config.providers.items():
            adapter = self.adapters.get(name)
            if adapter is None:
                continue
            credentials = "public" if not adapter.credentials else ("present" if adapter.configured() else "missing")
            health = _state(name).telemetry if transport().name == "live" else Telemetry("offline")
            result.append({"id": name, "version": adapter.version, "enabled": policy.enabled,
                           "credentials": credentials, "capabilities": adapter.capabilities,
                           "historical": adapter.historical, **vars(health)})
        return result

    def identity(self, profile: str) -> dict:
        return {
            "profile": profile,
            "config": self.config.model_dump(mode="json"),
            "adapters": {name: adapter.version for name, adapter in sorted(self.adapters.items())},
            "mode": "provider" if transport().name == "live" else "recorded",
            "configured": sorted(a.id for a in self.adapters.values() if
                                 transport().name != "live" or a.configured()),
        }
