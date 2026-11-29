import { useId } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { useApi } from "../../lib/api";
import { px } from "../../lib/format";
import { assetPath, marketMode, sourceName, type PriceHistory } from "../../lib/market";
import { useWorkspace } from "../../lib/workspace";
import { analysisPath } from "../../lib/analysis";
import { Icon } from "../../ui/Icon";
import { Empty } from "../../ui/Page";
import { PriceChange } from "../../ui/PriceChange";
import { Loading } from "../../ui/components";
import { ReportsFeed } from "../reports/Reports";
import { AssetLinks } from "./Watchlist";

const markets = [
  { symbol: "NVDA", name: "NVIDIA", kind: "Equity", mark: "N", color: "equity" },
  { symbol: "BTC-USD", name: "Bitcoin", kind: "Crypto", mark: "₿", color: "crypto" },
  { symbol: "GC=F", name: "Gold futures", kind: "Commodity", mark: "Au", color: "commodity" },
];

function MarketQuote({ symbol, name, kind, mark, color }: typeof markets[number]) {
  const gradient = useId();
  const result = useApi<PriceHistory>(`/history/${encodeURIComponent(symbol)}?interval=1d&period=1mo&limit=24`);
  const history = result.data;
  const bars = history?.candles ?? [];
  const latest = bars.at(-1);
  const previous = bars.at(-2);
  const low = Math.min(...bars.map(({ close }) => close));
  const high = Math.max(...bars.map(({ close }) => close));
  const points = bars.length > 1 ? bars.map(({ close }, index) => {
    const x = (index * 160) / (bars.length - 1);
    const y = 43 - ((close - low) * 35) / (high - low || 1);
    return `${x},${y}`;
  }).join(" ") : "";
  return <li className="market-quote">
    <div className="quote-identity">
      <span className={`quote-mark ${color}`} aria-hidden="true">{mark}</span>
      <div><Link to={assetPath(symbol)}><strong>{symbol}</strong><Icon name="chevron" size={15} /></Link>
        <span>{name} <span className="quote-kind">· {kind}</span></span></div>
    </div>
    <Loading loading={result.loading} error={result.error} retry={result.reload} />
    {history && (latest ? <>
      <div className="quote-reading">
        <div className="quote-price"><strong>{px(latest.close)}</strong><span>{history.currency}</span>
          {previous && <small>Previous close <PriceChange price={latest.close} input={previous.close} /></small>}
        </div>
        {points && <svg viewBox="0 0 160 50" preserveAspectRatio="none" className="sparkline" role="img"
          aria-label={`${symbol} daily adjusted closes over the past month`}>
          <defs><linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1" gradientUnits="objectBoundingBox">
            <stop offset="0%" stopColor="currentColor" stopOpacity=".20" /><stop offset="100%" stopColor="currentColor" stopOpacity="0" />
          </linearGradient></defs>
          <polygon points={`0,50 ${points} 160,50`} fill={`url(#${gradient})`} />
          <polyline points={points} />
        </svg>}
      </div>
      <div className="quote-source"><span>{history.provenance && `${sourceName(history.provenance.source_id)} · `}
        {history.actual_range?.end.slice(0, 10) ?? "Date unavailable"}</span><span>{marketMode(history.data_mode)}</span></div>
    </> : <p className="dim">Price unavailable · {marketMode(history.data_mode)}</p>)}
  </li>;
}

export function Home() {
  const { openSearch } = useOutletContext<{ openSearch: () => void }>();
  const { watchlist, recent } = useWorkspace();
  return <article className="home-page">
    <section className="home-intro" aria-labelledby="workspace-title">
      <div className="home-intro-content">
        <h1 id="workspace-title">Financial research workspace</h1>
        <p>Explore market data, run an AI analysis, and see the evidence behind every saved forecast.</p>
        <div className="row home-actions">
          <Link className="product-primary" to="/analysis"><Icon name="analysis" size={17} />New analysis</Link>
          <button type="button" className="hero-search" onClick={openSearch}><Icon name="search" size={17} />Find an asset</button>
        </div>
      </div>
      <section className="hero-quick" aria-labelledby="quick-title">
        <h2 id="quick-title">Analyze a ticker</h2>
        <ul>{markets.map(({ symbol, name }) => <li key={symbol}>
          <Link to={analysisPath(symbol)}><strong>{symbol}</strong><span>{name}</span><Icon name="arrow" size={16} /></Link>
        </li>)}</ul>
      </section>
    </section>
    <section className="market-overview" aria-label="Market overview">
      <div className="product-section-title">
        <div><h2>Market overview</h2><p>Latest available daily closes</p></div>
        <Link to="/explore">Explore markets <Icon name="arrow" size={15} /></Link>
      </div>
      <ul className="market-quotes">{markets.map((market) => <MarketQuote key={market.symbol} {...market} />)}</ul>
    </section>
    <div className="home-grid">
      <section className="product-panel recent-reports" aria-label="Recent research">
        <div className="product-section-title"><h2>Recent reports</h2><Link to="/reports">All reports <Icon name="arrow" size={15} /></Link></div>
        <ReportsFeed compact query="" />
      </section>
      <div className="home-column">
        <section className="product-panel" aria-label="Watchlist">
          <div className="product-section-title"><h2>Watchlist</h2><Link to="/watchlist">View all <Icon name="arrow" size={15} /></Link></div>
          {watchlist.length ? <AssetLinks symbols={watchlist.slice(0, 4)} /> : <Empty icon="star" title="Follow an asset">
            <p>Save a ticker from its asset page to find it here next time.</p><Link to="/explore">Find an asset</Link>
          </Empty>}
        </section>
        {recent.length > 0 && <section className="product-panel" aria-label="Recently viewed assets">
          <div className="product-section-title"><h2>Recently viewed</h2></div><AssetLinks symbols={recent.slice(0, 4)} />
        </section>}
      </div>
    </div>
  </article>;
}
