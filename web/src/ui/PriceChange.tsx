import { changeLabel, priceChange } from "../lib/format";

export function PriceChange({ price, input }: { price: number | null | undefined; input: number | null | undefined }) {
  const change = priceChange(price, input);
  const tone = change == null || Math.abs(change) < .005 ? "neutral" : change > 0 ? "positive" : "negative";
  return <span className={`price-change ${tone}`}>{changeLabel(change)}</span>;
}
