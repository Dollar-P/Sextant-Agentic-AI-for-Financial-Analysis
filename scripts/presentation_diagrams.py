"""Render versioned presentation diagrams from the implemented architecture."""
from __future__ import annotations

from html import escape
from pathlib import Path
from textwrap import wrap

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "presentation" / "diagrams"

DIAGRAMS = {
    "01-system-architecture": (
        "Sextant system architecture", "A local research workspace with a durable evaluation ledger",
        [("Browser workspace", "Asset research, saved reports and run controls", "web/src/features"),
         ("FastAPI and access policy", "Read-only market views and loopback-managed execution", "api/main.py • api/routes"),
         ("Plugin registry", "Manifests, source contracts and versioned execution policy", "core/registry.py"),
         ("Pipeline and model gateway", "Stages, tool calls, validation and committee output", "core/pipeline.py • core/llm"),
         ("Research ledger", "SQLite snapshots, experiments, forecasts and outcomes", "core/store.py • core/record.py"),
         ("Review and evaluation", "Baseline metrics, evidence links and portable ZIP exports", "evaluation • api/portable.py")]),
    "02-multi-source-data": (
        "Multi-source data infrastructure", "One normalized evidence layer serves both the workspace and the committee",
        [("Upstream sources", "EDGAR, Yahoo, Alpaca, FRED, BLS and news feeds", "core/data adapter modules"),
         ("Provider routing", "Capability, instrument, credentials and feed selection", "core/data/providers.py"),
         ("Transport and cache", "Timed requests, retries, pacing and fixture isolation", "core/data • SQLite TTL cache"),
         ("Normalization", "Currency, periods, completed bars and source timestamps", "core/data/market.py • sec.py"),
         ("Evidence and features", "Stable IDs, deterministic ratios, indicators and events", "core/data/research.py • plugins/features"),
         ("Research consumers", "Lazy workspace views and bounded tool envelopes", "api/asset_workspace.py • core/tools.py")]),
    "03-research-pipeline": (
        "End-to-end research pipeline", "Swing stages in execution order",
        [("Resolve and admit", "Identify instrument, model, horizon and budget", "resolve_asset • budget_check"),
         ("Price and volatility", "Bind canonical input and calculate realized sigma", "price_and_sigma • data_quality"),
         ("Research preparation", "Preload selected domains and build a news brief when eligible", "preload_evidence • news"),
         ("Analyst committee", "Run scoped analysts and record the evidence they receive", "analysts • weighted_mean"),
         ("Debate and judgment", "Bull opens, Bear rebuts, Bull replies, Judge adjusts", "debate • judge"),
         ("Forecast and record", "Produce Monte Carlo and baselines, then persist results", "forecast • record")]),
    "04-agent-tool-lifecycle": (
        "Agent tool calling lifecycle", "Model-visible capabilities depend on the role, asset and data profile",
        [("Build scoped context", "Choose role instructions and its relevant shared domains", "AgentContext.evidence_for"),
         ("Expose tool schemas", "Intersect manifest grants with eligible executable sources", "core/llm/gateway.py"),
         ("Validate the request", "Check tool name, ticker scope and JSON arguments", "core/tools.py • core/sources.py"),
         ("Execute the source", "Route data, validate compatibility and shape a bounded result", "SourceExecutor • Router"),
         ("Snapshot and return", "Send evidence IDs to the model and record latency, bytes and provenance", "save_snapshot • tool_result"),
         ("Audit the response", "Validate structured output and resolve citations against agent-visible data", "core/citations.py")]),
    "05-committee-debate": (
        "Multi-agent committee and debate", "Specialized outputs feed one bounded directional score",
        [("Asset and evidence", "Choose asset-aware weights and show relevant evidence by role", "RunContext • swing_default.yaml"),
         ("Five analysts", "Business, Technical, Valuation, Macro and Psychology", "plugins/agents"),
         ("Weighted aggregation", "Combine confidence-weighted scores across successful analysts", "weighted_mean"),
         ("Bull and Bear", "Present opposing mechanisms and answer the strongest counterpoint", "bull → bear → bull reply"),
         ("Judge", "Review the committee and debate, then clamp the adjustment", "VerdictOutput • judge stage"),
         ("Final score", "Pass the bounded score and confidence into the saved research result", "s_final • forecast stage")]),
    "06-ai-quant-forecast": (
        "AI and quantitative forecast integration", "Canonical market inputs and the committee score meet in the forecasters",
        [("Canonical bars", "Anchor current price and historical lookback to one price basis", "price_and_sigma"),
         ("Volatility and horizon", "Estimate per-step sigma and resolve the number of steps", "core/stats.py • config/settings.yaml"),
         ("Committee score", "Apply bounded analyst aggregation and Judge adjustment", "weighted_mean • judge"),
         ("Primary forecaster", "Use volatility, steps and score-induced drift for Monte Carlo GBM", "monte_carlo_gbm"),
         ("Quantitative comparators", "Random walk, momentum, SMA trend and quant-only swing baselines", "swing_default.yaml"),
         ("Saved comparison", "Compare distributions now and evaluate eligible outcomes later", "core/record.py • evaluation/evaluator.py")]),
    "07-monte-carlo": (
        "Monte Carlo forecasting pipeline", "Seeded simulation with an interpretable score contribution",
        [("Model inputs", "Price anchor, sigma per step, step count and bounded final score", "Forecast inputs"),
         ("Score drift", "Scale the per-step log drift by score, lambda and sigma over root T", "Monte Carlo μ adjustment"),
         ("Seeded sampling", "Draw normal log returns for each path and each step", "NumPy default_rng"),
         ("Price paths", "Cumulatively sum returns and exponentiate from the anchor", "GBM path calculation"),
         ("Distribution summaries", "Compute P10, P50, P90 and the share of final prices above the anchor", "Forecast output"),
         ("Report projection", "Save the percentile fan, seed and baseline comparisons", "core/record.py • ReportForecast.tsx")]),
    "08-evidence-and-point-in-time": (
        "Evidence, provenance and point-in-time controls", "Historical research uses explicitly eligible observations",
        [("Set the cutoff", "Historical runs receive a point-in-time executor with supplied bars", "core/tools.PointInTimeExecutor"),
         ("Filter market bars", "Reject unfinished bars and keep the caller-supplied historical price basis", "core/calendar.py"),
         ("Filter released data", "Check SEC acceptance and use a completed ALFRED vintage date", "sec.py • macro.py"),
         ("Attach provenance", "Retain accession, observation and retrieval fields with evidence IDs", "Evidence • ToolCall"),
         ("Resolve citations", "Restrict each citation to evidence that was visible to that agent", "core/citations.py"),
         ("Review and replay", "Use saved snapshots and export one versioned research package", "api/queries.py • api/portable.py")]),
    "09-profiles-and-ablation": (
        "Research profiles and data ablation", "Compare recorded configurations with the forecast basis held fixed",
        [("Control profile", "Explicit legacy profile uses the research prompt family", "legacy"),
         ("Single-domain profiles", "Enable technical, fundamental, macro or news evidence independently", "config/data_providers.yaml"),
         ("Full profile", "Enable all eligible domains with asset restrictions and scoped grants", "multi_source_full"),
         ("Experiment identity", "Hash fixed pipeline, prompts, models, providers and profile configuration", "core/experiments.py"),
         ("Record diagnostics", "Capture coverage, latency, tool calls, cost and citation resolution", "core/record.py"),
         ("Evaluate paired outcomes", "Examine eligible samples and baseline comparisons under plan v2.1", "evaluation • docs/evaluation_plan_v2.md")]),
}


def text(content, x, y, *, size=26, fill="#b8c7d5", weight=400):
    return f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" font-weight="{weight}">{escape(content)}</text>'


def render(title, subtitle, blocks):
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" role="img">',
        f'<title>{escape(title)}</title><desc>{escape(subtitle)}</desc>',
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#0c1724"/><stop offset="1" stop-color="#132739"/></linearGradient>',
        '<marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10" fill="none" stroke="#75c9cf" stroke-width="1.7"/></marker></defs>',
        '<rect width="1920" height="1080" fill="url(#bg)"/>',
        '<g font-family="Inter, Segoe UI, Arial, sans-serif">',
        text("SEXTANT  /  RESEARCH WORKSPACE", 93, 119, size=21, fill="#75c9cf", weight=700),
        text(title, 93, 192, size=56, fill="#eef5fa", weight=700),
        text(subtitle, 95, 247, size=26),
        '<path d="M94 278H1825" stroke="#46627a" stroke-width="2"/>',
    ]
    positions = [(92, 338), (698, 338), (1304, 338), (1304, 671), (698, 671), (92, 671)]
    for i in range(5):
        x1, y1 = positions[i]
        x2, y2 = positions[i+1]
        if y1 == y2:
            leftward = x2 < x1
            start, end = (x1 - 10, x2 + 524) if leftward else (x1 + 521, x2 - 14)
            path = f"M{start} {y1 + 116}H{end}"
        else:
            path = f"M{x1 + 255} {y1 + 235}V{y2 - 15}"
        out.append(f'<path d="{path}" fill="none" stroke="#75c9cf" stroke-width="4" marker-end="url(#arrow)"/>')
    for (x, y), (name, summary, source) in zip(positions, blocks):
        out.append(f'<rect x="{x}" y="{y}" width="512" height="228" rx="22" fill="#172d40" stroke="#41617a" stroke-width="2"/>')
        out.append(f'<rect x="{x + 30}" y="{y + 34}" width="52" height="5" rx="3" fill="#75c9cf"/>')
        out.append(text(name, x + 30, y + 82, size=31, fill="#eef5fa", weight=650))
        for line_number, line in enumerate(wrap(summary, 40)):
            out.append(text(line, x + 30, y + 124 + 29 * line_number, size=23))
        out.append(text(source, x + 30, y + 200, size=17, fill="#75c9cf", weight=600))
    out.append('<path d="M94 955H1825" stroke="#46627a" stroke-width="2"/>')
    out.append(text("SEXTANT  /  IMPLEMENTED COMPONENTS", 96, 1007, size=19, fill="#75c9cf", weight=700))
    out.append("</g></svg>")
    return "\n".join(out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (title, subtitle, blocks) in DIAGRAMS.items():
        (OUT / f"{name}.svg").write_text(render(title, subtitle, blocks), encoding="utf-8")


if __name__ == "__main__":
    main()
