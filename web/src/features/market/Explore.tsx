import { PageHeading } from "../../ui/Page";
import AssetSearch from "../../ui/AssetSearch";

export function Explore() {
  return <article className="product-page">
    <PageHeading title="Explore" text="Find an asset to examine its price history, fundamentals and news." />
    <section className="product-panel product-measure" aria-label="Asset discovery"><AssetSearch /></section>
  </article>;
}
