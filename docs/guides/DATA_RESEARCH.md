# Multi-source data research

## Setup and runs

From the repository root in PowerShell run the following. The optional
`.[dev,api,market]` install adds CCXT for Coinbase spot evidence.

```powershell
.venv\Scripts\python.exe -m pip install -e ".[dev,api]"
Push-Location web
npm.cmd ci
npm.cmd run build
Pop-Location
$env:SEXTANT_OFFLINE = "1"
$env:SEXTANT_DB = "data/demo.db"
.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Open [Sextant](http://127.0.0.1:8000), select **Research** mode in Settings and
start an NVDA analysis. Choose **Scripted mock**, **Swing**, the **1M** forecast
horizon and **Multi source full** under **Research data profile**. The shipped recorded market fixtures cover
NVDA daily, BTC-USD and GC=F. Sources without a recording report partial
coverage. **Plugins ? Data providers** lists credential presence and request
health. **Data & Evidence** in each report links captured fields and evidence
IDs to the snapshot retained at run time.

For a provider-mode check, clear any fixture override and set
`SEXTANT_OFFLINE=0`. Configure credentials through the ignored local `.env`,
then run `.venv\Scripts\python.exe scripts\validate_data_providers.py`. It
uses a throwaway database and the scripted model. For real model research, use
the dedicated [managed launcher](../../README.md#start-the-managed-research-app)
and the per-run confirmation screen. The selected research data profile is
included in preview admission and the saved experiment identity.

## Data profiles

| Profile | New evidence | Main consumers |
| --- | --- | --- |
| `legacy` | Existing source mix, with the same versioned evidence instructions as experimental profiles | Existing committee |
| `technical_enriched` | Feed-labeled daily bars, derived trend, volatility, volume, relative strength and Cboe VIX | Technical, Psychology, crypto Valuation |
| `fundamental_enriched` | EDGAR statements, ratios, annual growth and eligible TTM, disclosures, ownership transactions and curated peers | Business, stock Valuation |
| `macro_enriched` | BLS and FRED catalog, ALFRED on historical runs, yield curve and credit context | Macro, gold Valuation |
| `news_enriched` | Clustered Alpaca, GDELT, Yahoo, issuer SEC current reports and Federal Reserve release headlines | News Researcher, Business, Macro, Psychology |
| `multi_source_full` | All applicable evidence above | Existing committee |

The default **Standard data** selection retains the previous active prompts and
workflow. Use the explicit `legacy` profile as the control for experiments.
Use the same pipeline, prompts, model IDs, settings, seed, sample, decision
times and forecast horizons in each comparison. Profiles add evidence and
tool grants while retaining the Yahoo price basis for the existing price,
indicator, baseline and outcome path. Distinct market feeds appear as
labeled supplemental observations.

Saved report metadata includes coverage, preparation and tool bytes, tool
latency, provider failures, and exact evidence ID resolution counts. The
existing ledger records tracked model usage and cost. The numeric check remains
heuristic. A resolved citation ID says that the reference was visible to the
agent. For citation accuracy and unsupported factual claims, compare the
claim to the cited value, unit, date and source in the snapshot and record an
independent review. Compare forecast and calibration metrics using the current
[evaluation plan](../evaluation_plan_v2.md). The profiles do not change
evaluation eligibility, and no forecasting benefit has been established.

## Workspace, citations and export

Open **Explore** and choose an asset. Each workspace tab loads independently. Technicals let you compare the available daily feeds individually and toggle overlays on loaded bars. Fundamentals show tagged SEC reported lines and separate deterministic calculations. The news timeline filters by source and groups likely copies. Provider availability and retrieval time appear under **Provider coverage and freshness**.

Saved enriched reports show citation coverage under **Data & Evidence**. A resolved ID means the cited evidence was visible to that analyst. It does not establish that the claim accurately represents the evidence. The report header?s **Export research ZIP** downloads the saved run, its snapshots, versioned experiment, forecast distribution and usage information. The archive is UTF-8 and excludes credential fields.

For a dedicated paid live check, use `.venv\Scripts\python.exe scripts\validate_workspace_live.py`. It checks connectivity before invoking any inference and uses the managed launcher with a separate tracked USD 2.00 budget. The archived PAM screenshots show the earlier live report and are labeled separately from newly captured offline states.

## Point-in-time rules and limits

- SEC output requires a matching acceptance timestamp. Rows after the cutoff,
  wrong currencies and ambiguous duplicate facts are excluded. Historical
  symbol selection uses the supplied issuer ticker and the current SEC ticker
  map. Historical security identifiers and listing changes require separate
  confirmation. Cash-flow TTM requires compatible contiguous fiscal periods.
- ALFRED carries a date-level vintage. The cutoff selects the last completed
  Central calendar date. Observation dates are separate from publication
  timestamps. BLS and public FRED CSV provide current revised values.
- Historical enriched market and news tools are unavailable. The price stage
  and price tools share the supplied point-in-time executor bars. The caller
  must supply historically sound bars. Present-day adjusted Yahoo history
  alone does not prove historical availability.
- Trade-level VWAP, derivatives, full filing-section extraction, broad
  sector-benchmark and peer coverage, and estimates or transcripts remain
  incomplete. The daily VWAP output is a typical-price proxy. The optional
  price/EPS view uses raw IEX and reported annual EPS on a bounded share-class
  map. Check intervening corporate actions before comparing that ratio.
- News clustering uses canonical links and title similarity and may miss
  paraphrases or conflate related stories. Duplicate counts do not establish
  independent corroboration. The timeline uses titles and document metadata.
  Publisher content rights and paywalls still apply. External text is
  presented as untrusted evidence in the prompts.
