# Sextant · AI Financial Research Laboratory

**A local-first workspace for studying markets, testing investment hypotheses, and evaluating AI forecasts.**

Explore stocks, crypto, and gold futures. Run a committee of AI analysts on market evidence, then inspect the debate, the source snapshots, and a probabilistic price forecast alongside quantitative baselines. When an actual outcome is available, use the Research Lab to compare how the forecasts did.

[Quick start](#quick-start) · [Research workflow](#research-workflow) · [How it works](#how-it-works) · [Documentation](#documentation)

![Sextant dashboard with market prices, saved reports, and a watchlist](docs/presentation/screenshots/overview/dashboard.png)

*The Sextant dashboard in the offline demo, using recorded market data.*

## Quick start

Install **Python 3.11+** and **Node.js 20.19+ on Node 20, or 22.12 and later**. The offline demo uses recorded data and a scripted model, so you can try the workspace without API keys.

From PowerShell:

```powershell
git clone https://github.com/Dollar-P/Sextant-AI-Financial-Research-Laboratory.git
cd Sextant-AI-Financial-Research-Laboratory
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,api]"
npm.cmd --prefix web ci
npm.cmd --prefix web run build
.venv\Scripts\python.exe scripts\ui_smoke.py --serve --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Choose **Explore → NVDA → Run Analysis** to try a new report, or open **Reports** to inspect a seeded one. The demo uses a temporary database and discards it on exit.

<details>
<summary>macOS and Linux commands</summary>

```bash
git clone https://github.com/Dollar-P/Sextant-AI-Financial-Research-Laboratory.git
cd Sextant-AI-Financial-Research-Laboratory
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev,api]'
npm --prefix web ci
npm --prefix web run build
.venv/bin/python scripts/ui_smoke.py --serve --port 8000
```

</details>

## Research workflow

### 1. Explore an asset

Find an asset in **Explore** or press **Ctrl+K** (**⌘K** on Mac). The asset workspace brings its price chart, technical indicators, reported financials, macro series, and news into one view. Source coverage depends on the asset and provider.

![NVDA workspace with daily candlesticks, trading volume, and market context](docs/presentation/screenshots/overview/nvda.png)

*NVDA in the offline workspace. The Technicals, Fundamentals, Macro, and News tabs open directly from the asset.*

### 2. Run the AI committee

Choose a horizon and model profile in **AI Analysis**. In **Research** mode, **Multi source full** adds shared technical, fundamental, macro, and news evidence. Specialist analysts produce structured findings, Bull and Bear debate the case, and a Judge synthesizes the result. The run view shows analyst progress and tool activity.

![A saved PAM report showing Bull and Bear arguments beside the Judge's synthesis](docs/presentation/screenshots/agents/pam-debate-and-judge.png)

*Bull–Bear debate and Judge synthesis from the archived PAM Gemini run, viewed in the offline presentation workspace.*

### 3. Inspect the forecast and its evidence

**Forecast** shows the simulated price range, P10/P50/P90, and estimated P(up). Compare it with Random Walk, Momentum, SMA Trend, and Quant Only for the same starting price and horizon. **Data & Evidence** lets you inspect the source snapshots used in the report. **Export research ZIP** packages the saved run for review.

![PAM Monte Carlo forecast fan, price percentiles, and baseline comparison](docs/presentation/screenshots/forecasts/pam-monte-carlo-and-baselines.png)

*Forecast distribution and baselines from the same archived PAM Gemini report.*

![NVDA report showing evidence coverage, citation resolution, and source details](docs/presentation/screenshots/evidence/fixture-citations.png)

*Evidence and citation inspection in an NVDA report produced by the offline demo.*

### 4. Evaluate outcomes

Use **Research Lab → History** to find runs, **Experiments** to compare configurations, and **Evaluation** to inspect observed outcomes and baseline metrics such as directional hit rate, Brier score, and interval coverage. In provider mode, **Evaluate due forecasts** retrieves actual prices for eligible forecasts. Demo runs, verification runs, and legacy results are excluded from headline evaluation. The screenshot below uses an illustrative outcome from the R4 review workspace. [Research guide](docs/guides/RESEARCH_GUIDE.md) · [Evaluation plan](docs/evaluation_plan_v2.md)

![Research Lab Evaluation screen with outcome counts and baseline metrics](review/r4/r4-desktop-evaluation.png)

## How it works

![Swing pipeline from run admission and market evidence through the analyst committee, debate, forecasting, and persistence](docs/presentation/diagrams/03-research-pipeline.png)

The **React / TypeScript** workspace talks to a **FastAPI** backend over REST and receives run updates over Server-Sent Events. A plugin-based Python engine defines pipeline stages, analyst roles, tool access, forecasting methods, and metrics. Quantitative code computes indicators, volatility, and the Monte Carlo distribution. The committee interprets evidence and contributes a directional score to the forecast. **SQLite** stores runs, experiment configurations, and evidence snapshots. [System architecture](docs/design/ARCHITECTURE.md) · [Swing pipeline](pipelines/swing_default.yaml)

Forecast probabilities and intervals are model estimates. The report also shows the committee's self-assessed confidence. Evaluation depends on observed outcomes, sample size, and data availability.

## Run with Local or Gemini

After building the frontend, copy [`.env.example`](.env.example) to an ignored `.env` if you are setting up providers. Configure **Local** with `LOCAL_BASE_URL` and `LOCAL_MODEL` for an OpenAI-compatible endpoint such as LM Studio. Choose a model with tool calling and structured JSON support. For **Gemini**, set `GEMINI_API_KEY`, check the model IDs and price entries in [`config/models.yaml`](config/models.yaml), and review the pricing for your provider account.

This PowerShell setup enables managed Local research in a separate SQLite database. To enable Gemini as well, change the soft-stop flag below to `"1"` before starting the launcher. Stop the offline demo first if it is using the same port. Clear any custom `SEXTANT_FIXTURES` setting before running with provider data.

```powershell
$env:SEXTANT_DB = "data/research.db"
$env:SEXTANT_OFFLINE = "0"
$env:SEXTANT_ANALYSIS_ENABLE = "1"
$env:SEXTANT_ANALYSIS_GEMINI_SOFT_STOP = "0"
.venv\Scripts\python.exe scripts\serve_analysis.py --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) and select **Local · Swing** or, when enabled, **Gemini · Swing**. Managed profiles support **1W**, **1M**, and **3M** horizons. Review the models, inputs, and tracked cost estimate in the preview before confirming a run. Gemini estimates come from Sextant's local ledger. Billing details are available in the provider's dashboard. [Local setup](docs/guides/LOCAL_LLM.md) · [Provider and billing comparison](docs/history/MODEL_COMPARISON.md) · [Managed profile settings](config/analysis.yaml)

For market data exploration with scripted analysis, run `.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000`. For a reproducible offline run from the CLI:

```powershell
$env:SEXTANT_DB = "data/demo.db"
.venv\Scripts\python.exe cli.py run NVDA swing 1M --mock --offline --data-profile multi_source_full --seed 7
```

## Documentation

| Guide | What it covers |
| --- | --- |
| [Presentation gallery](docs/presentation/PRESENTATION_GUIDE.md) | Screenshots, architecture diagrams, and example report exports |
| [Data and providers](docs/guides/DATA_RESEARCH.md) · [Provider status](DATA_PROVIDER_STATUS.md) | Data sources, research profiles, configuration, and coverage |
| [Research guide](docs/guides/RESEARCH_GUIDE.md) | Experiment setup, ablations, baseline metrics, and point-in-time controls |
| [Architecture](docs/design/ARCHITECTURE.md) · [Plugin guide](docs/guides/PLUGIN_GUIDE.md) | Engine design and how to extend Sextant |
| [Release review](docs/history/FINAL_REVIEW.md) | Verification commands, validation results, and release limits |

Sextant grew out of [Funny Oracle](https://github.com/Dollar-P/funny-oracle) and is released under the [MIT License](LICENSE). Built for research and education.
