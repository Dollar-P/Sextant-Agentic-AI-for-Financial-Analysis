"""Config loading and validation: config/models.yaml, config/settings.yaml, config/mcp_servers.yaml, pipelines/*.yaml.

Replaces Funny Oracle `config.py`. Ported behaviour:
- `price_for`: exact id, then prefix match (suffixed ids, `local:`), dated entries, pessimistic fallback;
- `provider_for`: prefix rules (`local:` → openai_compat, `claude*` → claude, else gemini);
- `default_models`: model per role and mode per provider (`models_for`); local = `local:${LOCAL_MODEL}`;
- `MODEL_CUTOFFS` env override of knowledge cutoffs, now logged and exposed for the experiment config (D8).
.env is not loaded here; entry points call `dotenv.load_dotenv()` before reading config.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal, Mapping

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from core import ROOT
from core.contracts import ASSET_TYPES

log = logging.getLogger(__name__)

CONFIG_DIR = ROOT / "config"
PIPELINES_DIR = ROOT / "pipelines"
ROLES = ("analyst", "judge")
THINKING = Literal["none", "minimal", "low", "medium", "high"]


class ConfigError(ValueError):
    """A config file failed validation. The message names the file and the field."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def read_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"{path.name}: invalid YAML: {e}") from None


def _validate(model: type[BaseModel], data: Any, path: Path) -> Any:
    try:
        return model.model_validate(data)
    except ValidationError as e:
        errs = "; ".join(f"{'.'.join(str(x) for x in err['loc']) or '<root>'}: {err['msg']}" for err in e.errors())
        raise ConfigError(f"{path.name}: {errs}") from None


# === models.yaml ===============================================================================================

class Price(_Strict):
    until: date | None
    in_: float = Field(alias="in", ge=0)
    out: float = Field(ge=0)
    search: float = Field(ge=0)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    def as_dict(self) -> dict:
        return {"until": self.until, "in": self.in_, "out": self.out, "search": self.search}


class ModelEntry(_Strict):
    provider: Literal["gemini", "claude", "openai_compat", "mock"]
    prices: list[Price] = Field(min_length=1)
    cutoff: date | None = None

    @field_validator("prices")
    @classmethod
    def _dated(cls, v: list[Price]) -> list[Price]:
        if v[-1].until is not None:
            raise ValueError("the last price entry must have until: null")
        dated = [p.until for p in v[:-1]]
        if any(d is None for d in dated) or dated != sorted(dated):
            raise ValueError("price entries must be ordered by until, only the last one open-ended")
        return v


class RoleModels(_Strict):
    analyst: str
    judge: str


class ProviderSpec(_Strict):
    defaults: dict[Literal["swing", "scalp"], RoleModels] | None = None
    modes: list[Literal["swing", "scalp"]] = Field(default_factory=lambda: ["swing", "scalp"])


class ProviderRule(_Strict):
    prefix: str
    provider: Literal["gemini", "claude", "openai_compat", "mock"]


class Search(_Strict):
    enabled: bool
    claude_web_search_tool: str
    claude_web_search_max_uses: int = Field(ge=1)


class ModelsConfig(_Strict):
    default_provider: Literal["gemini", "claude", "openai_compat", "mock"]
    providers: dict[Literal["gemini", "claude", "openai_compat", "mock"], ProviderSpec]
    provider_rules: list[ProviderRule] = Field(min_length=1)
    thinking: dict[Literal["analyst", "judge", "debate"], THINKING]
    search: Search
    concurrency: dict[Literal["cloud"], int]
    reference_price_model: str
    default_estimate_usd: dict[Literal["swing", "scalp"], float]
    fallback_price: dict[Literal["in", "out", "search"], float]
    models: dict[str, ModelEntry] = Field(min_length=1)
    # filled by load_models(): MODEL_CUTOFFS overrides actually applied (model → ISO date or None)
    cutoff_overrides: dict[str, str | None] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _consistent(self) -> "ModelsConfig":
        if set(self.thinking) != {"analyst", "judge", "debate"}:
            raise ValueError("thinking needs analyst, judge and debate")
        if self.provider_rules[-1].prefix != "":
            raise ValueError("the last provider rule must have prefix '' (catch-all)")
        if self.default_provider not in self.providers or self.providers[self.default_provider].defaults is None:
            raise ValueError(f"default_provider {self.default_provider!r} needs defaults")
        if _entry(self.models, self.reference_price_model) is None:
            raise ValueError(f"reference_price_model {self.reference_price_model!r} has no models entry")
        for prov, spec in self.providers.items():
            for mode, roles in (spec.defaults or {}).items():
                if mode not in spec.modes:
                    raise ValueError(f"providers.{prov}.defaults.{mode}: mode not in providers.{prov}.modes")
                for role in ROLES:
                    m = getattr(roles, role)
                    e = _entry(self.models, m.replace("${LOCAL_MODEL}", "x"))
                    if e is None:
                        raise ValueError(f"providers.{prov}.defaults.{mode}.{role}: no models entry for {m!r}")
                    if e[1].provider != prov:
                        raise ValueError(f"providers.{prov}.defaults.{mode}.{role}: {m!r} belongs to {e[1].provider}")
        return self

    # --- lookups ---
    def entry(self, model: str) -> tuple[str, ModelEntry] | None:
        return _entry(self.models, model)

    def provider_for(self, model: str) -> str:
        key = model.removeprefix("models/")
        e = self.entry(key)
        if e is not None:
            return e[1].provider
        return next(r.provider for r in self.provider_rules if key.startswith(r.prefix))

    def price_for(self, model: str, on: date | None = None) -> dict:
        on = on or datetime.now(timezone.utc).date()
        e = self.entry(model.removeprefix("models/"))
        if e is None:
            log.warning("no price for model %r; using pessimistic fallback price", model)
            return dict(self.fallback_price)
        for p in e[1].prices:
            if p.until is None or on <= p.until:
                return p.as_dict()
        return e[1].prices[-1].as_dict()

    def cutoff_for(self, model: str) -> date | None:
        key = model.removeprefix("models/")
        if key in self.cutoff_overrides:
            v = self.cutoff_overrides[key]
            return date.fromisoformat(v) if v else None
        e = self.entry(key)
        return e[1].cutoff if e else None

    def default_models(self, provider: str, mode: str, env: Mapping[str, str] | None = None) -> dict[str, str]:
        """Model per role (Funny Oracle `models_for`). Raises for providers without v1 defaults (D9)."""
        env = os.environ if env is None else env
        spec = self.providers.get(provider)  # type: ignore[call-overload]
        if spec is None:
            raise ConfigError(f"unknown provider {provider!r}")
        if mode not in spec.modes:
            raise ConfigError(f"provider {provider!r} is not allowed for {mode} mode")
        if not spec.defaults or mode not in spec.defaults:
            raise ConfigError(f"provider {provider!r} has no default models for {mode}: choose a model per role")
        local = (env.get("LOCAL_MODEL") or "prism-ml/bonsai-27b").strip()
        roles = spec.defaults[mode]  # type: ignore[index]
        return {r: getattr(roles, r).replace("${LOCAL_MODEL}", local) for r in ROLES}


def _entry(models: Mapping[str, ModelEntry], model: str) -> tuple[str, ModelEntry] | None:
    """Exact id, else the longest key that is a prefix of the id (Funny Oracle price_for tolerance)."""
    if model in models:
        return model, models[model]
    keys = sorted((k for k in models if model.startswith(k)), key=len, reverse=True)
    return (keys[0], models[keys[0]]) if keys else None


def parse_cutoff_overrides(raw: str | None) -> dict[str, str | None]:
    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ConfigError(f"MODEL_CUTOFFS is not valid JSON: {e}") from None
    if not isinstance(data, dict):
        raise ConfigError("MODEL_CUTOFFS must be a JSON object {model: 'YYYY-MM-DD' | null}")
    out: dict[str, str | None] = {}
    for k, v in data.items():
        if v is not None:
            try:
                v = date.fromisoformat(str(v)).isoformat()
            except ValueError:
                raise ConfigError(f"MODEL_CUTOFFS[{k!r}] = {v!r} is not an ISO date") from None
        out[str(k)] = v
    return out


def load_models(path: Path | None = None, env: Mapping[str, str] | None = None) -> ModelsConfig:
    path = path or CONFIG_DIR / "models.yaml"
    env = os.environ if env is None else env
    cfg: ModelsConfig = _validate(ModelsConfig, read_yaml(path), path)
    overrides = parse_cutoff_overrides(env.get("MODEL_CUTOFFS"))
    for model, v in overrides.items():
        before = cfg.entry(model)
        log.warning("MODEL_CUTOFFS override: %s cutoff %s → %s", model,
                    before[1].cutoff if before else "(no models entry)", v)
    cfg.cutoff_overrides = overrides
    return cfg


# === settings.yaml =============================================================================================

PERIOD = r"^\d+(d|mo|y)$"
INTERVAL = r"^\d+(m|h|d|wk|mo)$"


class Horizon(_Strict):
    interval: str = Field(pattern=INTERVAL)
    minutes: int = Field(gt=0)
    steps: int | dict[str, int]

    @field_validator("steps")
    @classmethod
    def _steps(cls, v):
        if isinstance(v, dict):
            if set(v) != set(ASSET_TYPES):
                raise ValueError(f"steps per asset type must cover {list(ASSET_TYPES)}")
            if min(v.values()) <= 0:
                raise ValueError("steps must be positive")
        elif v <= 0:
            raise ValueError("steps must be positive")
        return v


class Window(_Strict):
    interval: str = Field(pattern=INTERVAL)
    period: str = Field(pattern=PERIOD)


class Sigma(_Strict):
    lookback: dict[Literal["swing", "scalp"], str]
    scalp_horizon_returns: dict[str, Window]
    min_horizon_returns: int = Field(ge=2)


class ForecastSettings(_Strict):
    lambda_: float = Field(alias="lambda", gt=0)
    mc_paths: int = Field(ge=100)
    fan_points: int = Field(ge=2)
    seed_policy: Literal["per_run"]

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Baselines(_Strict):
    tilt: float = Field(ge=0, le=1)
    tilt_unit: Literal["fraction_of_horizon_sigma"]
    confidence: float = Field(ge=0, le=1)
    momentum_lookback: dict[Literal["swing", "scalp"], int | Literal["horizon_steps"]]
    sma_fast: int = Field(ge=2)
    sma_slow: int = Field(ge=3)

    @model_validator(mode="after")
    def _sma(self) -> "Baselines":
        if self.sma_fast >= self.sma_slow:
            raise ValueError("sma_fast must be < sma_slow")
        if set(self.momentum_lookback) != {"swing", "scalp"}:
            raise ValueError("momentum_lookback needs swing and scalp")
        return self


class Tools(_Strict):
    max_tool_bytes: int = Field(gt=0)
    envelope_margin_bytes: int = Field(ge=0)
    cache_ttl_s: dict[Literal["intraday", "daily", "slow"], int]
    intraday_intervals: list[str]
    default_period: dict[str, str]

    @model_validator(mode="after")
    def _margin(self) -> "Tools":
        if self.envelope_margin_bytes >= self.max_tool_bytes:
            raise ValueError("envelope_margin_bytes must be smaller than max_tool_bytes")
        return self


class Evaluation(_Strict):
    min_n: int = Field(ge=1)
    calibration_min_n: int = Field(ge=1)
    bootstrap_samples: int = Field(ge=100)
    daily_target_wait_days: int = Field(ge=0)
    daily_data_lag_days: int = Field(ge=0)


class PointInTime(_Strict):
    history_period: str = Field(pattern=PERIOD)
    window_bars: int = Field(gt=0)
    min_bars: int = Field(gt=0)
    indicator_bars: int = Field(gt=0)
    price_history_default_period: str = Field(pattern=PERIOD)


class Settings(_Strict):
    horizons: dict[Literal["swing", "scalp"], dict[str, Horizon]]
    sigma: Sigma
    forecast: ForecastSettings
    baselines: Baselines
    tools: Tools
    evaluation: Evaluation
    point_in_time: PointInTime
    api: dict[Literal["max_concurrent_runs"], int]
    temperature: float = Field(ge=0, le=2)

    @model_validator(mode="after")
    def _cross(self) -> "Settings":
        if set(self.horizons) != {"swing", "scalp"}:
            raise ValueError("horizons needs swing and scalp")
        for name, h in self.horizons["swing"].items():
            if not isinstance(h.steps, dict):
                raise ValueError(f"horizons.swing.{name}.steps must be per asset type (daily bars differ)")
        if set(self.sigma.scalp_horizon_returns) != set(self.horizons["scalp"]):
            raise ValueError("sigma.scalp_horizon_returns must cover every scalp horizon")
        intervals = {h.interval for m in self.horizons.values() for h in m.values()}
        intervals |= {w.interval for w in self.sigma.scalp_horizon_returns.values()}
        missing = intervals - set(self.tools.default_period)
        if missing:
            raise ValueError(f"tools.default_period lacks {sorted(missing)}")
        return self

    def steps(self, mode: str, horizon: str, asset_type: str) -> int:
        s = self.horizons[mode][horizon].steps  # type: ignore[index]
        return s[asset_type] if isinstance(s, dict) else s


def load_settings(path: Path | None = None) -> Settings:
    path = path or CONFIG_DIR / "settings.yaml"
    return _validate(Settings, read_yaml(path), path)


# === mcp_servers.yaml ==========================================================================================

class McpServer(_Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    transport: Literal["stdio", "http"]
    command: list[str] | None = None
    url: str | None = None
    cwd: str = "."
    read_timeout_s: float = Field(default=60, gt=0)
    env_passthrough: list[str] = Field(default_factory=list)
    enabled: bool = False

    @model_validator(mode="after")
    def _transport(self) -> "McpServer":
        if self.transport == "stdio" and not self.command:
            raise ValueError(f"server {self.id}: stdio needs command")
        if self.transport == "http" and not self.url:
            raise ValueError(f"server {self.id}: http needs url")
        return self

    def resolved_command(self) -> list[str]:
        """'{python}' → the running interpreter, so the server never runs under a different Python from PATH."""
        return [sys.executable if c == "{python}" else c for c in (self.command or [])]

    def resolved_cwd(self) -> Path:
        p = Path(self.cwd)
        return p if p.is_absolute() else (ROOT / p).resolve()

    def resolved_env(self, env: Mapping[str, str] | None = None) -> dict[str, str]:
        env = os.environ if env is None else env
        return {k: env[k] for k in self.env_passthrough if k in env}


class McpServers(_Strict):
    servers: list[McpServer]

    @field_validator("servers")
    @classmethod
    def _unique(cls, v: list[McpServer]) -> list[McpServer]:
        ids = [s.id for s in v]
        if len(ids) != len(set(ids)):
            raise ValueError("server ids must be unique")
        return v


def load_mcp_servers(path: Path | None = None) -> McpServers:
    path = path or CONFIG_DIR / "mcp_servers.yaml"
    return _validate(McpServers, read_yaml(path), path)


# === pipelines/*.yaml ==========================================================================================

class _Params(_Strict):
    pass


class PriceAndSigma(_Params):
    lookback: str = Field(pattern=PERIOD)
    horizon_scale: bool = False


class News(_Params):
    search: Literal["auto", "grounded", "news_search", "news_tool", "news_web", "off"]
    max_turns: int = Field(default=3, ge=1)


class Analysts(_Params):
    agents: list[str] = Field(min_length=1)
    max_turns: int = Field(ge=1, le=20)
    timeout_s: float = Field(gt=0)
    weights: dict[str, dict[str, float]]

    @model_validator(mode="after")
    def _weights(self) -> "Analysts":
        if set(self.weights) != set(ASSET_TYPES):
            raise ValueError(f"weights need a row for each asset type {list(ASSET_TYPES)}")
        for asset, row in self.weights.items():
            extra = set(row) - set(self.agents)
            if extra:
                raise ValueError(f"weights.{asset}: {sorted(extra)} not in agents")
            if any(w < 0 for w in row.values()):
                raise ValueError(f"weights.{asset}: negative weight")
            if abs(sum(row.values()) - 1.0) > 1e-6:
                raise ValueError(f"weights.{asset} sum to {sum(row.values()):.4f}, must be 1")
        return self


class Aggregate(_Params):
    algorithm: str


class DebateTurn(_Strict):
    agent: str
    prompt: str
    turn: Literal["opening", "rebuttal", "reply"]
    words: int = Field(gt=0)


class Debate(_Params):
    thinking: Literal["debate", "analyst", "judge"]
    max_turns: int = Field(ge=1)
    turns: list[DebateTurn] = Field(min_length=1)


class Judge(_Params):
    max_adjustment: float = Field(gt=0, le=1)
    max_turns: int = Field(ge=1)


class ForecastStage(_Params):
    primary: str
    baselines: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> "ForecastStage":
        if self.primary in self.baselines or len(set(self.baselines)) != len(self.baselines):
            raise ValueError("baselines must be unique and must not repeat the primary forecaster")
        return self


ALWAYS_REQUIRED = ("analysts", "judge")

class PreloadEvidence(_Params):
    plugin: str = Field(pattern=r"^[a-z][a-z0-9_]*$")


BUILTIN_STAGES: dict[str, type[_Params] | None] = {
    "preload_evidence": PreloadEvidence,
    "resolve_asset": None, "budget_check": None, "price_and_sigma": PriceAndSigma, "data_quality": None,
    "news": News, "analysts": Analysts, "aggregate": Aggregate, "debate": Debate, "judge": Judge,
    "forecast": ForecastStage, "record": None,
}


class StageSpec(BaseModel):
    type: str
    params: dict[str, Any] = Field(default_factory=dict)


class Pipeline(BaseModel):
    id: str
    mode: Literal["swing", "scalp"]
    required_stages: list[str] = Field(default_factory=list)
    stages: list[StageSpec]

    def stage(self, type_: str) -> StageSpec | None:
        return next((s for s in self.stages if s.type == type_), None)


def parse_pipeline(data: Any, name: str = "pipeline", stage_plugins: set[str] | frozenset[str] = frozenset()) -> Pipeline:
    """Validate a pipeline document. `stage_plugins`: ids of loaded stage plugins (custom stage types)."""
    if not isinstance(data, dict):
        raise ConfigError(f"{name}: must be a mapping")
    extra = set(data) - {"id", "mode", "required_stages", "stages"}
    if extra:
        raise ConfigError(f"{name}: unknown keys {sorted(extra)}")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", str(data.get("id", ""))):
        raise ConfigError(f"{name}: id must be snake_case")
    if data.get("mode") not in ("swing", "scalp"):
        raise ConfigError(f"{name}: mode must be swing or scalp")
    specs: list[StageSpec] = []
    for i, raw in enumerate(data.get("stages") or []):
        if isinstance(raw, str):
            t, params = raw, {}
        elif isinstance(raw, dict) and len(raw) == 1:
            t, params = next(iter(raw.items()))
            params = params or {}
        else:
            raise ConfigError(f"{name}: stages[{i}] must be a name or a one-key mapping")
        if t not in BUILTIN_STAGES and t not in stage_plugins:
            raise ConfigError(f"{name}: stages[{i}]: unknown stage type {t!r}")
        model = BUILTIN_STAGES.get(t)
        if model is not None:
            try:
                params = model.model_validate(params).model_dump(by_alias=True)
            except ValidationError as e:
                errs = "; ".join(f"{'.'.join(str(x) for x in err['loc']) or '<root>'}: {err['msg']}"
                                 for err in e.errors())
                raise ConfigError(f"{name}: stage {t}: {errs}") from None
        elif t in BUILTIN_STAGES and params:
            raise ConfigError(f"{name}: stage {t} takes no parameters")
        specs.append(StageSpec(type=t, params=params))
    if not specs:
        raise ConfigError(f"{name}: no stages")
    types = [s.type for s in specs]
    if len(types) != len(set(types)):
        raise ConfigError(f"{name}: a stage type appears twice")
    req = data.get("required_stages") or []
    for must in ALWAYS_REQUIRED:                 # a forecast needs analysts and a judge (review decision)
        if must not in types:
            raise ConfigError(f"{name}: the {must} stage is missing (every pipeline needs {list(ALWAYS_REQUIRED)})")
        if must not in req:
            raise ConfigError(f"{name}: {must} must be listed in required_stages")
    if set(req) - set(types):
        raise ConfigError(f"{name}: required_stages {sorted(set(req) - set(types))} are not in stages")
    for first, then in (("analysts", "aggregate"), ("aggregate", "debate"), ("aggregate", "judge"),
                        ("judge", "forecast"), ("forecast", "record")):
        if first in types and then in types and types.index(first) > types.index(then):
            raise ConfigError(f"{name}: {first} must come before {then}")
    if data["mode"] == "scalp" and ("news" in types or "debate" in types):
        raise ConfigError(f"{name}: scalp pipelines have no news or debate stage")
    return Pipeline(id=data["id"], mode=data["mode"], required_stages=req, stages=specs)


def load_pipeline(path: Path, stage_plugins: set[str] | frozenset[str] = frozenset()) -> Pipeline:
    p = parse_pipeline(read_yaml(path), path.name, stage_plugins)
    if p.id != path.stem:
        raise ConfigError(f"{path.name}: id {p.id!r} must equal the file name")
    return p


def load_pipelines(folder: Path | None = None, stage_plugins: set[str] | frozenset[str] = frozenset()) -> dict[str, Pipeline]:
    folder = folder or PIPELINES_DIR
    return {p.stem: load_pipeline(p, stage_plugins) for p in sorted(folder.glob("*.yaml"))}


# === everything ================================================================================================

class Config(BaseModel):
    models: ModelsConfig
    settings: Settings
    mcp: McpServers
    pipelines: dict[str, Pipeline]


def load_all(env: Mapping[str, str] | None = None) -> Config:
    """Load and validate every config file; raises ConfigError naming the first problem."""
    cfg = Config(models=load_models(env=env), settings=load_settings(), mcp=load_mcp_servers(),
                 pipelines=load_pipelines())
    for p in cfg.pipelines.values():
        fc = p.stage("forecast")
        if fc and set(fc.params.get("baselines", [])) & {"sma_trend", "quant_only"} and p.mode == "scalp":
            raise ConfigError(f"{p.id}: sma_trend / quant_only are swing-only baselines (MIGRATION D1)")
    return cfg
