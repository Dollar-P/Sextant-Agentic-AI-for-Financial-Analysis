"""RunContext: everything one pipeline run reads and writes (typed slots), plus helpers stages share."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from core import cost
from core.agents import AgentContext
from core.contracts import AgentReport, DebateArgument, Forecast, NewsBrief, ToolCall, VerdictOutput
from core.events import EventSink


class AgentExecutor:
    """Per-agent view of the run's executor: emits tool_call / tool_result events and keeps this agent's results
    (checks such as unverified_numbers compare the agent's numbers with what *it* saw)."""

    def __init__(self, base, agent: str, events: EventSink):
        self.base, self.agent, self.events = base, agent, events
        self.results: list = []

    async def list_tools(self):
        return await self.base.list_tools()

    async def call(self, name, args=None) -> tuple[dict, ToolCall]:
        from core.privacy import redact

        await self.events.emit("tool_call", agent=self.agent, tool=name, args=redact(dict(args or {})))
        data, tc = await self.base.call(name, args)
        base_result = next((r for r in reversed(getattr(self.base, "results", [])) if r.call is tc), None)
        if base_result is not None:
            self.results.append(base_result)
        else:                                                   # executors without a results list (test fakes)
            from core.tools import ToolResult

            self.results.append(ToolResult(name, dict(args or {}), data, tc))
        payload = data.get("data") if isinstance(data, dict) else None
        items = payload.get("items", []) if isinstance(payload, dict) else []
        providers = sorted({str(item["from"]) for item in items if isinstance(item, dict) and item.get("from")})
        if base_result and base_result.provenance and not providers:
            providers = [base_result.provenance.source_id]
        await self.events.emit("tool_result", agent=self.agent, tool=name, ms=tc.latency_ms, bytes=tc.result_bytes,
                               ok=tc.error is None, error=redact(tc.error), providers=providers,
                               evidence_items=len(items), snapshot_id=tc.snapshot_id)
        return data, tc


@dataclass
class RunContext:
    run_id: str
    pipeline: Any                      # core.config.Pipeline
    ticker: str
    mode: str
    horizon: str
    provider: str
    models: dict[str, str]
    llm: Any
    executor: Any
    registry: Any
    settings: Any
    events: EventSink
    as_of: datetime | None = None
    seed: int | None = None
    save: bool = True
    source: str = "cli"
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    # --- slots written by stages ---
    asset_type: str = "stock"
    steps: int = 0
    weights: dict[str, float] = field(default_factory=dict)
    est_cost_usd: float = 0.0
    bars: Any = None
    price_now: float = 0.0
    sigma: float = 0.0
    sigma_source: str = ""
    degraded: list[str] = field(default_factory=list)
    search_mode: str = "off"
    news: NewsBrief | None = None
    news_state: dict = field(default_factory=lambda: {"state": "skipped", "reason": "stage_not_configured"})
    reports: list[AgentReport] = field(default_factory=list)
    s_raw: float = 0.0
    debate: list[DebateArgument] = field(default_factory=list)
    verdict: VerdictOutput | None = None
    s_final: float = 0.0
    confidence: float = 0.0
    forecasts: dict[str, tuple[Forecast, bool, str, dict]] = field(default_factory=dict)  # id → (fc, primary, ver, values)
    target_time: datetime | None = None
    indicator_features: dict | None = None
    used_plugins: list[tuple[Any, dict | None]] = field(default_factory=list)
    prompt_ids: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    experiment_id: int | None = None
    elapsed_s: float = 0.0
    features: Any = None               # core.features.FeatureComputer (set by the runner)
    tags: list[str] = field(default_factory=list)
    data_profile: str = "legacy"
    data_identity: dict = field(default_factory=dict)
    data_domains: tuple[str, ...] = ()
    shared_evidence: dict[str, dict] = field(default_factory=dict)
    stage_snapshots: dict[str, int] = field(default_factory=dict)   # name → snapshot id (ctx.snapshot)
    _agent_execs: dict[str, AgentExecutor] = field(default_factory=dict)

    @property
    def local(self) -> bool:
        return self.provider == "openai_compat"

    @property
    def now(self) -> datetime:
        return self.as_of or self.started_at

    @property
    def interval(self) -> str:
        return self.settings.horizons[self.mode][self.horizon].interval

    @property
    def ok_reports(self) -> list[AgentReport]:
        return [r for r in self.reports if r.ok]

    def stage_params(self, type_: str) -> dict:
        s = self.pipeline.stage(type_)
        return dict(s.params) if s else {}

    def active_agents(self) -> list[str]:
        agents = self.stage_params("analysts").get("agents", [])
        return [a for a in agents if self.weights.get(a, 0) > 0]

    def agent_executor(self, agent: str) -> AgentExecutor:
        if agent not in self._agent_execs:
            self._agent_execs[agent] = AgentExecutor(self.executor, agent, self.events)
        return self._agent_execs[agent]

    def agent_ctx(self) -> AgentContext:
        minutes = self.settings.horizons[self.mode][self.horizon].minutes
        extra = {"horizon_end": (self.now + timedelta(minutes=minutes)).date().isoformat(),
                 "since_date": (self.now - timedelta(days=14)).date().isoformat()}
        return AgentContext(ticker=self.ticker, asset_type=self.asset_type, mode=self.mode, horizon=self.horizon,
                            interval=self.interval, news=self.news, as_of=self.as_of, extra_vars=extra,
                            shared_evidence=self.shared_evidence, data_domains=self.data_domains,
                            research=bool(self.data_identity))

    def snapshot(self, name: str, tool: str, args: dict, payload: dict, provenance) -> int | None:
        """Snapshot data a stage fetched itself (not through a tool), so its numbers have provenance like tool
        results do. Generic: any built-in or plugin stage may call it. Stored only when the run is saved; the id
        is kept in `stage_snapshots[name]` and recorded with the run. Never raises."""
        if not self.save:
            return None
        from core.tools import save_snapshot

        try:
            sid = save_snapshot(self.run_id, tool, args, payload, provenance)
        except Exception:                                   # provenance must never break a run
            import logging

            logging.getLogger(__name__).exception("snapshot %s failed", name)
            return None
        self.stage_snapshots[name] = sid
        return sid

    async def cost_update(self) -> None:
        if not self.events.enabled:
            return
        await self.events.emit("cost_update", run_cost_thb=cost.usd_to_thb(cost.run_cost(self.run_id)),
                               run_cost_actual_thb=cost.usd_to_thb(cost.run_cost_actual(self.run_id)),
                               total_spent_thb=cost.usd_to_thb(cost.total_spent_usd()),
                               budget_thb=self.llm.guard.budget_thb)
