# Sextant

Sextant is a local-first workspace for financial research. Explore an asset, run an AI-assisted analysis, inspect supporting evidence, and compare a probabilistic price forecast with simple baselines. Sextant descends from Funny Oracle and keeps its focus on research and education. [Architecture](docs/design/ARCHITECTURE.md), [Funny Oracle](https://github.com/Dollar-P/funny-oracle).

- **Home** shows market prices, recent reports, and your watchlist. Choose a ticker in **Analyze a ticker** to open its setup directly. Use **Explore** or **Ctrl+K** (**⌘K** on Mac) to find a ticker from anywhere.
- **AI Analysis** opens the horizon and profile controls as soon as you select an asset. The scripted demo has no model charge. Managed Local and Gemini runs require approval on the individual preview.
- **Reports** lets you find saved research by ticker. Open a report to read the executive summary, forecast distribution, bull and bear cases, risks, and sources.
- **Research Lab** filters reports and jobs, compares experiment configurations, and links to **Evaluation** for saved outcomes, baselines and descriptive ablations. **Plugins** lists registered tools, pipelines, model pricing and the prompt editor.
- **Settings** lets you choose Light, Dark or System and switch between Standard and Research mode. Standard starts with plain-language views and Research brings detailed controls forward. Both use the same engine and ledger.

## Install on Windows

Use Python **3.11 or newer**. The checked frontend lockfile uses Vite's Node requirement of **20.19+ on Node 20, or 22.12+**. The release checkpoint used Python 3.13 and Node 22.14. Google Chrome is required for the browser smoke tests. From the repository root in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,api]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Push-Location web
npm.cmd ci
npm.cmd run build
Pop-Location
```

Keep credentials and host settings in the ignored `.env`. Existing environment variables take precedence. The default database is `data/sextant.db`. Set `SEXTANT_DB` to use a separate research, demo or test database. Relative database paths resolve from the repository root. To work with a copy of an existing database, use `scripts/copy_dev_db.py`, which opens the source read-only. [Environment template](.env.example), [Project dependencies](pyproject.toml), [Database copy helper](scripts/copy_dev_db.py).

## Choose how to start Sextant

| Goal | Startup | Market data and analysis |
| --- | --- | --- |
| Explore a seeded demo | `.venv\Scripts\python.exe scripts\ui_smoke.py --serve --port 8000` | Recorded fixtures, sample reports and scripted mock analysis in an isolated copy. Open the printed URL. |
| Explore current data with mock-only execution | `.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000` | Current provider data by default. This FastAPI entry point can start only scripted mock analysis. Set `SEXTANT_OFFLINE=1` for fixtures. |
| Do personal research with Local or Gemini | `.venv\Scripts\python.exe scripts\serve_analysis.py --port 8000` | Dedicated one-worker IPv4 loopback launcher. Real analysis requires explicit server opt-in, live market data mode, a configured profile and per-run confirmation. |

For the frontend development workflow, `scripts\dev.ps1 -Offline` starts the mock-only API and Vite with recorded fixtures. The production frontend served by the API uses the build in `web/dist`. The demo can run without credentials. Keep using the same loopback URL to retain appearance, interface mode, sidebar, watchlist and recent assets in that browser. The demo ledger is discarded when the demo exits. The optional `--serve-analysis` mode of the smoke harness uses fake providers to demonstrate the confirmation and progress screens. [Development script](scripts/dev.ps1), [Offline harness](scripts/ui_smoke.py), [Managed launcher](scripts/serve_analysis.py).

## Start the managed research app

Stop any server using that port. Use a dedicated personal database and remove any `SEXTANT_FIXTURES` override from your shell or `.env`. This command enables managed execution while leaving Gemini disabled. To enable Gemini, configure it as described below before starting the launcher.

```powershell
$env:SEXTANT_DB = "data/research.db"
$env:SEXTANT_OFFLINE = "0"
$env:SEXTANT_ANALYSIS_ENABLE = "1"
$env:SEXTANT_ANALYSIS_GEMINI_SOFT_STOP = "0"
.venv\Scripts\python.exe scripts\serve_analysis.py --port 8000
```

Open [Sextant on loopback](http://127.0.0.1:8000). The managed launcher is for one owner on their own machine. It enforces same-origin confirmation and uses a database execution lock. A fixture-mode server makes real execution unavailable. Health reports the database name and data mode. [Health endpoint](http://127.0.0.1:8000/api/health), [Server policies](api/analysis_profiles.py).

### Local via LM Studio

1. Load a model in LM Studio and start its OpenAI-compatible server. Choose a model that supports tool calls and structured JSON. The model's speed and financial reasoning depend on the model and hardware.
2. Set `LOCAL_BASE_URL` in `.env`, for example `http://127.0.0.1:1234/v1`. Set `LOCAL_MODEL` to the exact model ID returned by that server. Use the ID without the `local:` prefix. For the example above, the following reads the model list without generating output.

   ```powershell
   (Invoke-RestMethod 'http://127.0.0.1:1234/v1/models').data | Select-Object id
   ```

3. In **Run Analysis**, select **Local · Swing**. **Quick** disables reasoning effort during synthesis. **Deep** enables it for selected steps and can take longer. Sextant has a configured provider charge of zero for Local. Hardware and hosted-model costs are external to Sextant. [Local setup and thinking behavior](docs/guides/LOCAL_LLM.md), [Local gateway](core/llm/providers/openai_compat.py).

### Gemini

1. Add your `GEMINI_API_KEY` to the ignored `.env`. Review pricing, entitlements and limits for that credential and project before enabling it.
2. Check the exact model IDs for the analyst and judge roles under `providers.gemini.defaults.swing`. Each ID needs a Gemini entry with positive input and output prices in `config/models.yaml`. The reviewed configuration used `gemini-3.5-flash-lite` for both roles. A preview shows the active configuration and its pricing assumptions.
3. Change `SEXTANT_ANALYSIS_GEMINI_SOFT_STOP` to `1` in the launcher environment. Restart the managed launcher and select **Gemini · Swing**. Preview generates no inference and supplies no connectivity guarantee. Review the individual run and give explicit approval before confirming. [Configured models and pricing](config/models.yaml), [Gemini soft stop and allowed profiles](config/analysis.yaml), [Real validation results](docs/history/MODEL_COMPARISON.md).

The shipped managed profiles allow `swing_default` with **1W**, **1M** and **3M** horizons. The scripted mock can also open the configured scalp pipeline and horizons. The CLI has its own run flags and defaults and can use a real provider. Use both `--mock` and `--offline` for an offline CLI demo. Use a separate database for those runs.

```powershell
$env:SEXTANT_DB = "data/demo.db"
.venv\Scripts\python.exe cli.py run NVDA swing 1M --mock --offline
```

## Multi-source research

Asset Workspace tabs load independently and use the same normalized evidence as agent tools. Technicals identify the selected feed and allow overlays on the loaded bars. Fundamentals show original SEC units and fiscal periods. News groups copies and identifies publisher, publication and retrieval times. Opening these views makes no model call. Saved reports offer **Export research ZIP** in the report header. [Presentation assets](docs/presentation/PRESENTATION_GUIDE.md), [Workspace upgrade progress](WORKSPACE_INTEGRITY_PROGRESS.md).


In **Research** mode, choose a **Research data profile** when starting an analysis. Select **Multi source full** to prepare shared technical, SEC, macro and news evidence and grant the committee the corresponding tools. **Plugins ? Data providers** shows configuration, supported capabilities and observed status. Saved reports show research coverage and evidence links under **Data & Evidence**.

```powershell
$env:SEXTANT_DB = "data/demo.db"
.venv\Scripts\python.exe cli.py run NVDA swing 1M --mock --offline --data-profile multi_source_full --seed 7
```

Edit `config/data_providers.yaml` for provider priorities and availability. Put credentials in `.env` using `.env.example` as a reference. Standard runs use the existing data flow. [Provider status and validation](DATA_PROVIDER_STATUS.md), [Research profiles and setup](docs/guides/DATA_RESEARCH.md).

## Daily research workflow

1. Open **Explore** and find a ticker such as NVDA, BTC-USD or GC=F. Try the price chart's range controls. Check observation dates and source links in **Technicals**, **Fundamentals**, **Macro** and **News**. Current market views label recorded fixture and provider data. Select **Watch** to keep an asset on your watchlist.
2. Open **Run Analysis** from the asset or choose an asset in **AI Analysis**. Set the horizon and profile, then review the terms. Research mode includes the verification toggle for a `smoke` run outside headline evaluation. Check the exact models, data mode and cost terms before confirming a managed run.
3. Follow analyst progress and open the saved report when it appears. Cancellation stops at cooperative boundaries. An admitted call can still finish. Interrupted jobs remain visible in **Research Lab → History → Analysis jobs** and require a new deliberate launch if you choose to run again.
4. Start in **Overview** and open **Forecast** for P10, P50, P90 and baseline comparisons. **Data & Evidence** opens the original source snapshots. Expand **More research detail** in Standard mode for the analyst outputs, debate and run metadata. Model-reported confidence is the committee's self-assessment. Estimated P(up) comes from the forecast distribution. Each saved report has its own input price, timestamp and evidence.
5. Use **Reports** for a ticker search and **Research Lab → History** for detailed filtering. Open **Experiments** to compare configurations and **Evaluation** for saved outcomes and baseline metrics. In provider data mode, **Evaluate due forecasts** fetches actual prices for eligible due outcomes. Use **Plugins** to inspect source and model configuration or open the versioned prompt editor. [Research workflow and metrics](docs/guides/RESEARCH_GUIDE.md).

## Budget and billing

| Figure | Meaning |
| --- | --- |
| **Admission estimate** | The conservative managed Gemini quote. It includes the base estimate and a Search allowance where applicable. The server admits a preview only if it fits the tracked limits. |
| **Observed median** | A descriptive median of recent completed matching tracked runs, displayed with the sample count. One observation is a small sample. |
| **Tracked list-price cost** | Sextant's usage ledger multiplied by configured prices, including tracked Search units. Managed Gemini checks this ledger before each call. |
| **Estimated after local Search allowance** | Sextant's ledger estimate applying its configured Search allowance. The allowance is an application setting. |
| **Independently billed cost** | The provider's own billing record. Sextant does not import it. Billing tier, credits, taxes and reporting delays can affect what you see in the provider dashboard. |

`BUDGET_THB` and `USD_THB` define the configured total. The shipped Gemini profile's **$0.50 tracked soft stop** blocks further calls once that threshold is reached. An in-flight call can exceed it, or return incomplete billing metadata. Use the same research database to maintain a consistent local ledger. Separate databases do not share tracked spend. [Budget implementation](core/cost.py), [Configuration and tracked-price comparison](docs/history/MODEL_COMPARISON.md#preview-tracked-cost-and-billing).

## Known limitations

- This is an exploratory research tool. The saved distributions and model confidence do not establish predictive power or calibration. Automated confirmatory collection is deferred under evaluation plan v2.1.
- Models can misread units, indicators, timing and citations. Check decision-critical claims against the actual snapshot and upstream source. Ticker relevance is heuristic, and news feeds may include broader market context.
- Provider coverage, publication times and market data freshness vary. Vendor fundamentals may lack an observation time or fiscal basis. CPI YoY is unavailable when its comparison month is missing. Older reports retain their historical evidence. Some intraday windows use the visibly flagged volatility fallback.
- Historical evidence is readable and can be replayed as saved events. The managed launch form has no exact historical input or timestamp replay for new inference. Billing imports, portfolio or order management, plugin editing and a visual pipeline builder are outside this release.

## Project folders

| Folder | Purpose |
| --- | --- |
| `web/src/features/` | Analysis, market, reports, lab, plugins and workspace pages. |
| `web/src/ui/`, `web/src/styles/`, `web/src/lib/` | Shared interface components, themes, API client and formatting. |
| `api/`, `core/`, `evaluation/`, `mcp_server/` | Server routes, pipeline engine, evaluation and MCP tools. |
| `plugins/`, `pipelines/`, `prompts/`, `templates/`, `config/` | Plugin extensions, pipeline definitions, prompts and settings. |
| `tests/`, `api/tests/`, `web/e2e/` | Python and browser verification, including recorded market fixtures. |
| `docs/` | Architecture, guides, plans and milestone history. |

A fresh install creates its database under `data/` when it needs to save a run. To continue with your personal research, point `SEXTANT_DB` at your existing database and configure your local `.env`.

## More documentation

- [Research Guide](docs/guides/RESEARCH_GUIDE.md) for experiment design, ablations, evaluation and bias controls.
- [Plugin Guide](docs/guides/PLUGIN_GUIDE.md) for extension contracts, tests and versioning.
- [Final Review](docs/history/FINAL_REVIEW.md) for the verified release, limits and deferred research directions.
- [UI plan](docs/plans/UI_UX_PLAN.md) and [workspace change history](docs/history/UI_UX_PROGRESS.md).
- [Progress](docs/history/PROGRESS.md) for the milestone record and [R4 review](docs/history/R4_REPORT.md) for walkthroughs and screenshots.
