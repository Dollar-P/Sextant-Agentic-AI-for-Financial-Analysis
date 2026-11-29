import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../../lib/api";
import { assetPath, marketMode, type SearchResults } from "../../lib/market";
import { Loading } from "../../ui/components";
import { PageHeading } from "../../ui/Page";
import { Icon } from "../../ui/Icon";
import AssetSearch from "../../ui/AssetSearch";
import { LaunchForm } from "./AnalysisLaunch";

export function Analysis() {
  const [query] = useSearchParams();
  const ticker = (query.get("ticker") ?? "").trim().toUpperCase().slice(0, 100);
  const instrument = useApi<SearchResults>(ticker ? `/tickers/search?remote=false&q=${encodeURIComponent(ticker)}` : null);
  const symbol = instrument.data?.normalized_query;
  const identity = instrument.data?.results.find((item) => item.symbol === symbol);
  return <article className="product-page analysis-page">
    <PageHeading title="AI Analysis" text="Choose an asset, set a forecast horizon and review your run." />
    <div className="analysis-setup-grid research-workspace">
      <div className="analysis-setup-main">
        <Loading loading={instrument.loading} error={instrument.error} retry={instrument.reload} />
        {symbol && instrument.data ? <>
          <div className="product-panel selected-asset">
            <div className="selected-asset-identity"><span className="product-row-icon"><Icon name="explore" /></span>
              <div><h2>{symbol}</h2><p>{identity?.name ?? marketMode(instrument.data.data_mode)}</p></div></div>
            <Link className="product-secondary" to="/analysis">Change asset</Link>
          </div>
          <LaunchForm key={symbol} symbol={symbol} />
        </> : !instrument.loading && <section className="product-panel" aria-label="Choose an asset">
          {instrument.data && <p className="workspace-notice" role="status">Enter a valid ticker to continue.</p>}
          <AssetSearch action="analysis" />
        </section>}
      </div>
      <aside className="product-panel analysis-help">
        <h2>Before you start</h2>
        <p>The scripted demo saves a sample report at $0 in model charges. Configured providers show their terms before you approve a run.</p>
        <div className="analysis-help-links">
          {symbol && <Link to={assetPath(symbol)}><Icon name="explore" size={17} /> Explore {symbol}</Link>}
          <Link to="/runs?view=jobs"><Icon name="clock" size={17} /> Analysis job history</Link>
          <Link to="/settings"><Icon name="settings" size={17} /> Provider settings</Link>
        </div>
      </aside>
    </div>
  </article>;
}
