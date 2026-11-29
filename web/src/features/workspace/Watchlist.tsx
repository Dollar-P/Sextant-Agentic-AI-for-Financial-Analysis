import { Link } from "react-router-dom";
import { assetPath } from "../../lib/market";
import { useWorkspace } from "../../lib/workspace";
import { Icon } from "../../ui/Icon";
import { Empty, PageHeading } from "../../ui/Page";
import { WatchButton } from "../../ui/WatchButton";

export function AssetLinks({ symbols, watch = false }: { symbols: string[]; watch?: boolean }) {
  return <ul className="product-list">{symbols.map((symbol) => <li className="asset-list-row" key={symbol}>
    <Link className="product-list-link" to={assetPath(symbol)}><span className="product-row-icon"><Icon name={watch ? "star" : "clock"} size={17} /></span>
      <strong>{symbol}</strong><Icon name="chevron" size={14} /></Link>{watch && <WatchButton symbol={symbol} iconOnly />}
  </li>)}</ul>;
}

export function Watchlist() {
  const { watchlist } = useWorkspace();
  return <article className="product-page">
    <PageHeading title="Watchlist" text="Keep the assets you follow in one place on this browser.">
      <Link className="product-secondary" to="/explore">Find assets <Icon name="arrow" size={16} /></Link>
    </PageHeading>
    <section className="product-panel product-measure" aria-label="Watched assets">{watchlist.length ? <AssetLinks symbols={watchlist} watch /> :
      <Empty icon="star" title="Your watchlist is empty"><p>Find an asset and select Watch to add it.</p><Link to="/explore">Explore assets</Link></Empty>}</section>
  </article>;
}
