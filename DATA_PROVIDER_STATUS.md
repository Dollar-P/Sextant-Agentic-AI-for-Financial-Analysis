# Data provider status

## Workspace upgrade validation

The original user-supplied PAM report retrieved Yahoo Finance, Alpaca IEX, Alpaca News, FRED, BLS and Federal Reserve release evidence. These were historical results from an earlier application revision. The updated adapter paths were exercised offline. The authenticated Gemini preflight and nine provider endpoint preflights all failed to connect from the executor at 19:30 UTC on November 28, 2026. New billable model requests and tracked spend were both zero. See [live validation receipt](docs/presentation/validation/live-validation.json).

| Provider | PAM archive outcome | Changes and present verification |
| --- | --- | --- |
| SEC EDGAR | Invalid upstream data for statements | The old selection expected US GAAP and domestic forms. The updated selector covers IFRS, 20-F and 6-K, uses original currency units and filters by filing acceptance. AAPL and PAM public filing values were independently checked and used in presentation fixtures. The original failed response was not retained. [PAM 20-F](https://www.sec.gov/Archives/edgar/data/1469395/000129281426002185/pamform20f_2025.htm) |
| Stooq | Invalid upstream data | CSV validation distinguishes empty data, access challenges and format changes. Entitlement, redistribution terms and live CSV coverage remain unverified. |
| Cboe | Request rejected | Redirects are distinguished from other rejected requests. The original status and response are unavailable. The adapter still uses the documented public historical CSV path and preserves access controls. |
| GDELT | Unmapped entity | The curated issuer name now resolves PAM. Live Doc API coverage is unverified. |
| Yahoo, Alpaca, FRED, BLS, Federal Reserve releases | Normalized observations were present in the archive | The asset workspace now uses the shared evidence paths. The canonical Yahoo forecast basis is preserved. The new preflights returned no HTTP status in this environment. |


Adapter coverage below reflects implemented contracts and offline verification. The
application's live probes returned no usable rows in this workspace. The account's
endpoint entitlements and feed latency remain unverified.

| Provider | Authentication | Implemented endpoint and data | Coverage, limits and use rights | Agent integration and live result |
| --- | --- | --- | --- | --- |
| Yahoo Finance | Existing yfinance session behavior | Adjusted OHLCV, Yahoo headline metadata and existing legacy fundamentals | Vendor-defined instruments, adjustments and coverage. The application's data access does not grant redistribution rights. | Forecast anchor and legacy tools. Supplemental daily technicals and news are wired through fixtures. Yahoo DNS requests timed out. |
| Alpaca | Key and secret present in local .env | `GET /v2/stocks/{symbol}/bars` with `feed=iex`, `adjustment=raw`. `GET /v1beta1/news` with metadata only. | Basic market data documents IEX and 200 historical requests/minute. IEX is a single venue. News permission and delay depend on entitlement. No SIP or commercial data endpoint is requested. [Market data plans](https://docs.alpaca.markets/us/docs/about-market-data-api), [News API](https://docs.alpaca.markets/us/reference/news-3). | Technical, Valuation and news evidence use fixture-tested IEX and news. Direct requests failed to connect. |
| Stooq | No key sent | `/q/d/l/` US-symbol daily CSV | US ticker mappings only. Current adjustment basis and history depth remain unverified. Provider download page returned a browser verification challenge. Redistribution rights and quotas remain unverified. [Stooq downloads](https://stooq.com/db/h/). | Supplemental Technical evidence, fixture tested. Direct request failed to connect. |
| Coinbase via CCXT | Public spot market data | `fetch_ohlcv` for `BTC/USD` and `ETH/USD`, daily | Coinbase only, USD quote, capped request window, gaps may occur. No futures or consolidated volume. The adapter enables CCXT pacing. Availability and terms depend on venue. [CCXT manual](https://github.com/ccxt/ccxt/wiki/Manual), [Coinbase candles](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles). | Technical and compatible benchmark evidence, fixture tested. CCXT was absent and pip found no installable distribution in this environment. |
| Cboe | Public CSV | `VIX_History.csv` daily VIX close | VIX measures S&P 500 option-implied volatility. Publication timestamp and live download quotas remain unverified. The public download does not establish redistribution permission. [Cboe historical volatility data](https://www.cboe.com/tradable-products/vix/vix-historical-data). | Technical and Psychology evidence, fixture tested. Direct request failed to connect. |
| SEC EDGAR | Fair-access identifying User-Agent present, no API key | Ticker map, submissions and archives, XBRL company facts and Form 4 primary XML | US GAAP standardized concepts and USD facts. Segment and issuer-specific taxonomy coverage is limited. The SEC publishes a 10 requests/second fair-access ceiling. Document contents can incorporate third-party material. [SEC data APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), [SEC access and fair use](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data). | Business, Valuation and 8-K events integrated. Fixture tests cover values, cutoff, form and unit selection. Ticker map failed to connect for AAPL, NVDA and KO. |
| FRED | API key present, separate keyless CSV | `/fred/series/observations` and public graph CSV | Catalog covers growth, inflation, labor, rates, credit, financial conditions, liquidity, oil and the dollar. Coverage and redistribution terms are series specific. API quota not confirmed. [FRED observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html), [Data citation and permissions](https://fred.stlouisfed.org/help/graphs/share-my-fred-graph/cite). | Macro and gold Valuation. Both transports failed to connect. |
| ALFRED via FRED | FRED API key present | Same observations endpoint with matching real-time start and end | Date precision. Use the last completed Central date and preserve the requested vintage. Intraday release time remains unknown. [Real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html). | Historical Macro tools, vintage fixtures passed. Direct request failed to connect. |
| BLS | Public single-series requests. Local registration key present and unused. | `/publicAPI/v2/timeseries/data/{series}` for CPI, unemployment and payroll | Latest revised observations, no historical release clock. BLS documents 25 daily queries for unregistered use and 500 for registered use. Local TTL reduces repeated requests. [Signatures](https://www.bls.gov/developers/api_signature_v2.htm), [BLS limits](https://www.bls.gov/developers/api_faqs.htm). | Primary macro coverage for mapped series. Fixture passed. Direct request failed to connect. |
| GDELT | Public | DOC 2.0 ArticleList JSON for a curated entity name, English and seven days | Headline, link and GDELT first-seen time. Coverage and first-seen are independent of publisher timestamps. Request quota unconfirmed. Rights to publisher text remain with publishers. [DOC 2.0 documentation](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/). | News Researcher, Macro, Business and Psychology. Fixture dedup passed. Direct request failed to connect. |
| Federal Reserve RSS | Public | Official press releases feed | Recent release metadata, no expectation or consensus. No provider quota verified. [Federal Reserve feeds](https://www.federalreserve.gov/feeds/feeds.htm). | Official macro event context in timeline. Fixture passed. Direct request failed to connect. |

## Optional and deferred

Finnhub, SimFin, FMP, BEA, EIA and Census credential fields are present locally
and have no active adapter. Endpoint-level entitlements were not verified. FMP
advertises 250 calls/day on Basic and lists annual ratios and financial news on a
paid tier. BEA, EIA and Census offer official APIs but were deferred behind the
four core domains. Twelve Data and Alpha Vantage lack credentials and remain
deferred. Binance archives, Dukascopy, Treasury direct, New York Fed direct,
issuer IR feeds and Finnhub news remain deferred. [FMP plans](https://site.financialmodelingprep.com/pricing-plans),
[BEA API](https://apps.bea.gov/api/signup/), [EIA open data](https://www.eia.gov/opendata/),
[Census API guide](https://www.census.gov/data/developers/guidance/api-user-guide.html).

## Validation receipts

`scripts/validate_data_providers.py` attempted 18 checks at 18:43 UTC on November 28, 2026 across AAPL, NVDA, KO,
BTC-USD, ETH-USD and GC=F, including separate FRED and ALFRED requests. The
first normalized checks returned connection failures or an unavailable CCXT package.
Yahoo reported DNS resolution timeouts when its local cache was redirected to a
temporary directory. No credential or returned upstream error body was included
in the receipts.

Original SEC filings independently corroborate two inputs used in offline
normalization tests. Apple reports FY2025 net sales of USD 416,161 million for
the year ended September 27, 2025. NVIDIA reports FY2026 revenue of USD
215,938 million and net income of USD 120,067 million for the year ended
January 25, 2026. These document checks establish the source amounts. The
application did not retrieve them through the live EDGAR endpoints here.
[Apple 10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm),
[NVIDIA 10-K](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm).

`tests/core/test_research_data.py` verifies evidence delivery to the actual
Technical, Business, Valuation, Macro, Psychology and News Researcher prompt
assembly using fixture data and the scripted model. Live market, macro and news
cross-checks and real-model ingestion remain open.
