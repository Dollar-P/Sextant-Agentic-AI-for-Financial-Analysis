"""Typed contracts shared by core and plugins.

Data contracts are ported from Funny Oracle `core/schemas.py`. The Pro (v2) variants are now the only variants:
`_HidesProDefaults`, the Arena verdict headline and the trading field `no_trade_reason` are dropped. New: `extras`,
`flags`, plugin/prompt versions on reports, `Provenance`/`SourceResult` for sources, `AlgoInputs`/`AlgoOutput`
for algorithms, and the plugin manifests validated by `core/registry.py`.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AssetType = Literal["stock", "crypto", "gold"]
ASSET_TYPES: tuple[str, ...] = ("stock", "crypto", "gold")
Mode = Literal["swing", "scalp"]
PluginKind = Literal["source", "feature", "forecaster", "aggregator", "metric", "check", "agent", "stage"]
PLUGIN_KINDS: tuple[str, ...] = ("source", "feature", "forecaster", "aggregator", "metric", "check", "agent", "stage")
ALGO_KINDS: tuple[str, ...] = ("feature", "forecaster", "aggregator", "metric", "check")

SNAKE = r"^[a-z][a-z0-9_]*$"
SEMVER = r"^\d+\.\d+\.\d+$"


# --- sources ---------------------------------------------------------------------------------------------------

class Provenance(BaseModel):
    """Where a number came from. Every source result carries one; snapshots store it."""

    source_id: str                      # e.g. "yfinance", "fred", "<server>:<tool>" for external MCP tools
    url: str | None = None
    fetched_at: datetime
    as_of: datetime | None = None       # time of the newest data point
    params: dict[str, Any] = Field(default_factory=dict)
    point_in_time: bool = False


class SourceResult(BaseModel):
    """What a source plugin's `run()` returns. Never raised: errors are values."""

    data: dict[str, Any] | None = None
    provenance: Provenance | None = None
    error: str | None = None
    evidence: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None and self.data is not None

    def envelope(self, now: datetime) -> dict[str, Any]:
        """The LLM-facing payload, byte-compatible with Funny Oracle's `safe_tool` envelope:
        {"as_of": <utc iso>, "data": {...}} or {"as_of": ..., "error": "...", "data": null}.
        `as_of` is the fetch time, as in Funny Oracle (`now` when the source gave no provenance)."""
        t = self.provenance.fetched_at if self.provenance else now
        as_of = t.isoformat(timespec="seconds")
        if self.error is not None or self.data is None:
            return {"as_of": as_of, "error": (self.error or "no data")[:300], "data": None}
        return {"as_of": as_of, "data": self.data}


class ToolCall(BaseModel):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    latency_ms: float = 0.0
    result_bytes: int = 0
    error: str | None = None
    snapshot_id: int | None = None
    evidence_id: str | None = None


# --- agent / debate / judge outputs ----------------------------------------------------------------------------

DECIMAL_SCORE = "decimal from -1.0 to 1.0, e.g. 0.35 or -0.2, NOT a percentage"
DECIMAL_CONF = "decimal from 0.0 to 1.0, e.g. 0.7, NOT a percentage"
KEY_POINTS = "3-5 short bullet points citing numbers from tools"


class ScenarioProbs(BaseModel):
    """Probabilities of the bull / base / bear outcome; normalised to sum 1 in code."""

    bull: float = Field(description="decimal 0..1")
    base: float = Field(description="decimal 0..1")
    bear: float = Field(description="decimal 0..1")

    def normalized(self) -> "ScenarioProbs":
        vals = [max(0.0, float(v)) for v in (self.bull, self.base, self.bear)]
        tot = sum(vals)
        if tot <= 0:
            return ScenarioProbs(bull=1 / 3, base=1 / 3, bear=1 / 3)
        return ScenarioProbs(bull=vals[0] / tot, base=vals[1] / tot, bear=vals[2] / tot)


class KeyLevels(BaseModel):
    support: list[float] = Field(default_factory=list, description="support prices from tool results")
    resistance: list[float] = Field(default_factory=list, description="resistance prices from tool results")


class Catalyst(BaseModel):
    date: str = Field(description="ISO date YYYY-MM-DD")
    event: str = Field(description="e.g. earnings, CPI, FOMC")
    impact: Literal["high", "medium", "low"] = Field(default="medium", description="high | medium | low")


class AgentOutput(BaseModel):
    """What an analyst LLM must return (Funny Oracle `AgentOutputPro`)."""

    score: float = Field(description="-1 (strong down) .. +1 (strong up) for the horizon")
    confidence: float = Field(description="0..1; lower if data is conflicting or insufficient")
    key_points: list[str] = Field(description=KEY_POINTS)
    reasoning: str = Field(description="<= 120 words")
    sources: list[str] = Field(default_factory=list, description="tool names or URLs used")
    scenario_probs: ScenarioProbs = Field(description="bull/base/bear probabilities, decimals summing to 1")
    key_levels: KeyLevels = Field(description="support / resistance prices (empty lists if not applicable)")
    invalidation: str = Field(description="one sentence: the observable fact that would prove this view wrong")
    extras: dict[str, Any] | None = Field(default=None, description="agent-specific fields (output_extras schema)")


class AgentOutputStrict(AgentOutput):
    """Local provider: LM Studio's JSON schema ignores min/max, so ranges are validated here (LOCAL_LLM.md)."""

    score: float = Field(ge=-1.0, le=1.0, description=DECIMAL_SCORE)
    confidence: float = Field(ge=0.0, le=1.0, description=DECIMAL_CONF)
    key_points: list[str] = Field(min_length=1, max_length=6, description=KEY_POINTS)


class AgentReport(BaseModel):
    """A stored analyst report. A failed agent has `error` set and is dropped from the aggregate."""

    agent: str
    agent_version: str = ""
    prompt_id: str = ""
    model: str = ""
    score: float = 0.0
    confidence: float = 0.0
    key_points: list[str] = Field(default_factory=list)
    reasoning: str = ""
    sources: list[str] = Field(default_factory=list)
    scenario_probs: ScenarioProbs | None = None
    key_levels: KeyLevels | None = None
    invalidation: str | None = None
    extras: dict[str, Any] | None = None
    trace: list[ToolCall] = Field(default_factory=list)
    citations: dict[str, Any] | None = None
    research_input: dict[str, Any] | None = None
    cost_usd: float = 0.0
    flags: list[str] = Field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class NewsBrief(BaseModel):
    bullets: list[str] = Field(description="5-8 concise news bullets relevant to the asset")
    links: list[str] = Field(default_factory=list)


class DebateOutput(BaseModel):
    argument: str = Field(description="the argument; respect the word limit in the instructions")
    strongest_opponent_point: str = Field(description="the opponent point being rebutted, in one short sentence")


class DebateArgument(DebateOutput):
    """One turn of the sequential debate: Bull opens → Bear rebuts → Bull replies."""

    side: Literal["bull", "bear"]
    turn: Literal["opening", "rebuttal", "reply"] | None = None


class VerdictOutput(BaseModel):
    """What the judge LLM returns (Funny Oracle `VerdictPro` without `no_trade_reason`)."""

    adjustment: float = Field(description="-0.2..+0.2 adjustment to the team score")
    final_confidence: float = Field(description="0..1")
    headline: str = Field(description="one plain, factual line summarising the committee view")
    summary: str = Field(description="2-4 sentences")
    key_risks: list[str] = Field(description="2-4 key risks")
    thesis: str = Field(description="the committee view in at most 80 words")
    invalidation: str = Field(description="one sentence: what would prove the thesis wrong within the horizon")
    catalysts: list[Catalyst] = Field(description="dated events inside the horizon; empty list if none")


class VerdictStrict(VerdictOutput):
    adjustment: float = Field(ge=-1.0, le=1.0, description="decimal from -0.2 to 0.2, e.g. 0.05, NOT a percentage")
    final_confidence: float = Field(ge=0.0, le=1.0, description=DECIMAL_CONF)


Verdict = VerdictOutput   # stored as returned, after the judge stage clamps adjustment and confidence

STRICT_SCHEMAS: dict[type, type] = {AgentOutput: AgentOutputStrict, VerdictOutput: VerdictStrict}


# --- forecasts and algorithms ----------------------------------------------------------------------------------

class Forecast(BaseModel):
    price_now: float
    p10: float
    p50: float
    p90: float
    prob_up: float
    sigma_per_step: float
    steps: int
    step_label: str
    fan: dict[str, list[float]] = Field(default_factory=dict)   # step, p10, p50, p90 per step


class AlgoInputs(BaseModel):
    """Inputs handed to `compute()`. Plugins read only what their manifest declares in `inputs`."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    bars_by_interval: dict[str, Any] = Field(default_factory=dict)    # interval → OHLCV DataFrame (UTC index)
    payloads: dict[str, dict[str, Any]] = Field(default_factory=dict)  # tool name → source data
    reports: list[AgentReport] = Field(default_factory=list)
    forecasts: list[dict[str, Any]] = Field(default_factory=list)      # evaluated forecasts (metrics)
    context: dict[str, Any] = Field(default_factory=dict)              # ticker, asset_type, mode, horizon, now …

    def bars(self, interval: str):
        if interval not in self.bars_by_interval:
            raise KeyError(f"no bars for interval {interval!r} (declare it in the manifest inputs)")
        return self.bars_by_interval[interval]


class AlgoOutput(BaseModel):
    """What `compute()` returns. Features fill `values`; checks fill `flags`; forecasters `forecast`;
    aggregators `score`; metrics `metric` (core.stats.Metric.to_dict())."""

    values: dict[str, Any] = Field(default_factory=dict)
    flags: list[str] = Field(default_factory=list)
    forecast: Forecast | None = None
    score: float | None = None
    metric: dict[str, Any] | None = None


# --- plugin manifests ------------------------------------------------------------------------------------------

def check_json_schema(schema: dict[str, Any], what: str) -> dict[str, Any]:
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as e:
        raise ValueError(f"{what} is not a valid JSON Schema: {e.message}") from None
    return schema


def _require_defaults(schema: dict[str, Any], path: str = "params_schema") -> None:
    """Every parameter needs a default: resolved params enter the experiment hash, so nothing may be implicit."""
    for name, prop in (schema.get("properties") or {}).items():
        if not isinstance(prop, dict):
            raise ValueError(f"{path}.{name} must be an object")
        if prop.get("type") == "object" and "properties" in prop and "default" not in prop:
            _require_defaults(prop, f"{path}.{name}")
        elif "default" not in prop:
            raise ValueError(f"{path}.{name} has no default (every parameter needs one)")


def defaults_of(schema: dict[str, Any]) -> dict[str, Any]:
    """Resolved default params from a params_schema (nested objects without their own default are recursed)."""
    out: dict[str, Any] = {}
    for name, prop in (schema.get("properties") or {}).items():
        if "default" in prop:
            out[name] = prop["default"]
        elif prop.get("type") == "object":
            out[name] = defaults_of(prop)
    return out


# feature:<id> declares a dependency on another feature plugin; its outputs arrive in context["features"][<id>]
# source:<tool>?k=v&k2=v2 passes fixed arguments to the tool (e.g. source:get_indicators?interval=1wk)
INPUT_RE = re.compile(r"^(bars:[0-9]+[a-z]+:[0-9]+|source:[a-z][a-z0-9_]*(\?[a-z_]+=[A-Za-z0-9._=-]+(&[a-z_]+=[A-Za-z0-9._=-]+)*)?"
                      r"|feature:[a-z][a-z0-9_]*|reports|forecasts|context)$")


def _check_inputs(v: list[str]) -> list[str]:
    for s in v:
        if not INPUT_RE.match(s):
            raise ValueError(f"input {s!r} must look like bars:<interval>:<n>, source:<tool>, feature:<id>, reports, "
                             "forecasts or context")
    return v


class Manifest(BaseModel):
    """Fields common to every plugin manifest (ARCHITECTURE §4)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=SNAKE)
    kind: PluginKind
    version: str = Field(pattern=SEMVER)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    enabled: bool = True
    params_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object", "properties": {}})
    requires_env: list[str] = Field(default_factory=list)

    @field_validator("params_schema")
    @classmethod
    def _params(cls, v: dict[str, Any]) -> dict[str, Any]:
        check_json_schema(v, "params_schema")
        if v.get("type") != "object":
            raise ValueError("params_schema must have type: object")
        _require_defaults(v)
        return v

    @field_validator("requires_env")
    @classmethod
    def _env_names(cls, v: list[str]) -> list[str]:
        for n in v:
            if not re.fullmatch(r"[A-Z][A-Z0-9_]*", n):
                raise ValueError(f"requires_env entry {n!r} is not an UPPER_SNAKE env var name")
        return v

    @field_validator("inputs", check_fields=False)
    @classmethod
    def _inputs(cls, v: list[str]) -> list[str]:
        return _check_inputs(v)

    def default_params(self) -> dict[str, Any]:
        return defaults_of(self.params_schema)

    def feature_dependencies(self) -> list[str]:
        """Feature ids this plugin needs: `feature:<id>` inputs, plus an agent's injected `features`."""
        deps = [s.split(":", 1)[1] for s in (getattr(self, "inputs", None) or []) if s.startswith("feature:")]
        for ids in (getattr(self, "features", None) or {}).values():
            deps += [i for i in ids if i not in deps]
        return deps


class OutputSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1)   # the LLM reads this
    unit: str = Field(min_length=1)          # e.g. "%", "pp", "x", "label", "price"


class BundleSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: str                      # source whose bars feed the features
    features: list[str] = Field(min_length=1)
    layout: str                     # field mapping, e.g. compute_all_v1


class SourceManifest(Manifest):
    kind: Literal["source"]
    tool_name: str = Field(pattern=SNAKE)
    input_schema: dict[str, Any]
    asset_types: list[AssetType] = Field(min_length=1)
    cache_ttl_s: int = Field(ge=0)
    point_in_time: bool
    payload_max_bytes: int = Field(default=2048, gt=0)
    bundle: BundleSpec | None = None
    data_domain: Literal["technical", "fundamental", "macro", "news"] | None = None
    data_capability: str | None = None

    @field_validator("input_schema")
    @classmethod
    def _input_schema(cls, v: dict[str, Any]) -> dict[str, Any]:
        return check_json_schema(v, "input_schema")


class FeatureManifest(Manifest):
    kind: Literal["feature"]
    inputs: list[str] = Field(min_length=1)
    outputs: dict[str, OutputSpec] = Field(min_length=1)


class ForecasterManifest(Manifest):
    kind: Literal["forecaster"]
    inputs: list[str] = Field(default_factory=lambda: ["context"])
    modes: list[Mode] = Field(default_factory=lambda: ["swing", "scalp"], min_length=1)


class AggregatorManifest(Manifest):
    kind: Literal["aggregator"]
    inputs: list[str] = Field(default_factory=lambda: ["reports", "context"])


class MetricManifest(Manifest):
    kind: Literal["metric"]
    inputs: list[str] = Field(default_factory=lambda: ["forecasts"])
    unit: str = Field(min_length=1)
    higher_is_better: bool
    min_n: int = Field(default=30, ge=1)


class CheckManifest(Manifest):
    kind: Literal["check"]
    inputs: list[str] = Field(min_length=1)
    on_fail: Literal["flag", "retry", "lower_confidence"]
    flags: dict[str, str] = Field(min_length=1)     # flag → description


class StageManifest(Manifest):
    kind: Literal["stage"]
    reads: list[str] = Field(default_factory=list)   # RunContext slots read
    writes: list[str] = Field(default_factory=list)  # RunContext slots written


AGENT_OUTPUTS = ("report", "debate", "verdict", "news_brief")


class AgentManifest(Manifest):
    kind: Literal["agent"]
    display_name: str | None = None
    role: str = Field(min_length=1)
    template: str = Field(pattern=r"^[a-z][a-z0-9_]*@v\d+$")
    research_template: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]*@v\d+$")
    focus: str | None = Field(default=None, pattern=r"^v\d+$")   # analysts: focus/vN.md; helpers: none
    output: Literal["report", "debate", "verdict", "news_brief"] = "report"   # which output contract it returns
    model_role: Literal["analyst", "judge"]
    thinking: Literal["none", "minimal", "low", "medium", "high", "debate"] | None = None   # overrides models.yaml
    tools: dict[str, list[str]] = Field(default_factory=dict)
    research_tools: dict[str, list[str]] = Field(default_factory=dict)
    features: dict[str, list[str]] = Field(default_factory=dict)   # injected features per asset type ("*" default)
    uses_search: bool = False
    uses_news_brief: bool = False
    methods: list[str] = Field(default_factory=list)
    max_turns: int = Field(default=8, ge=1, le=20)
    output_extras: dict[str, Any] | None = None
    checks: list[str] = Field(default_factory=list)

    @field_validator("tools", "research_tools", "features")
    @classmethod
    def _per_asset(cls, v: dict[str, list[str]], info) -> dict[str, list[str]]:
        bad = set(v) - {"*", *ASSET_TYPES}
        if bad:
            raise ValueError(f"{info.field_name} keys must be '*' or an asset type, got {sorted(bad)}")
        return v

    @field_validator("output_extras")
    @classmethod
    def _extras(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if v is None else check_json_schema(v, "output_extras")

    def tools_for(self, asset_type: str) -> list[str]:
        return self.tools.get(asset_type, self.tools.get("*", []))

    def features_for(self, asset_type: str) -> list[str]:
        return self.features.get(asset_type, self.features.get("*", []))

    @model_validator(mode="after")
    def _report_needs_focus(self) -> "AgentManifest":
        if self.output == "report" and self.focus is None:
            raise ValueError("an analyst (output: report) needs a focus version")
        return self


class MethodCard(BaseModel):
    """Front matter of plugins/methods/<id>.md."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=SNAKE)
    version: str = Field(pattern=SEMVER)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    applies_to_agents: list[str] = Field(min_length=1)
    asset_types: list[AssetType] = Field(min_length=1)
    required_features: list[str] = Field(default_factory=list)
    body: str = ""

    @model_validator(mode="after")
    def _body(self) -> "MethodCard":
        if not self.body.strip():
            raise ValueError("method card has no procedure after the front matter")
        return self


MANIFESTS: dict[str, type[Manifest]] = {
    "source": SourceManifest, "feature": FeatureManifest, "forecaster": ForecasterManifest,
    "aggregator": AggregatorManifest, "metric": MetricManifest, "check": CheckManifest,
    "stage": StageManifest, "agent": AgentManifest,
}

