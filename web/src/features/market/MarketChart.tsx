import { useEffect, useRef, useState } from "react";
import { num, px } from "../../lib/format";
import type { Candle } from "../../lib/market";

const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

export default function MarketChart({ candles, overlays = {} }: { candles: Candle[]; overlays?: Record<string, (number | null)[]> }) {
  const [selected, setSelected] = useState<number | null>(null);
  const [chartWidth, setChartWidth] = useState(864);
  const figure = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!figure.current) return;
    const observer = new ResizeObserver(([entry]) => setChartWidth(Math.max(160, Math.round(entry.contentRect.width))));
    observer.observe(figure.current);
    return () => observer.disconnect();
  }, []);
  const index = Math.min(selected ?? candles.length - 1, candles.length - 1);
  const bar = candles[index];
  if (!bar) return null;

  const chartHeight = Math.max(205, Math.round(chartWidth * 358 / 864));
  const left = 10, right = chartWidth - 62, priceTop = 15;
  const priceBottom = chartHeight * .68, volumeTop = chartHeight * .75, volumeBottom = chartHeight - 23;
  const highs = candles.map((c) => c.high);
  const lows = candles.map((c) => c.low);
  const lines = Object.values(overlays).flatMap((values) => values.filter((value): value is number => value != null));
  const min = Math.min(...lows, ...lines), max = Math.max(...highs, ...lines);
  const margin = Math.max((max - min) * .075, Math.abs(max) * .001, .0001);
  const low = min - margin, high = max + margin;
  const step = (right - left) / candles.length;
  const width = Math.min(15, step * .62);
  const priceY = (v: number) => priceTop + (high - v) / (high - low) * (priceBottom - priceTop);
  const x = (i: number) => left + (i + .5) * step;
  const volumeMax = Math.max(0, ...candles.map((c) => c.volume ?? 0));
  const hasVolume = candles.some((c) => c.volume != null);
  const ticks = Array.from({ length: 5 }, (_, i) => low + (high - low) * i / 4);
  const dates = [...new Set([0, Math.floor((candles.length - 1) / 2), candles.length - 1])];
  return <figure className="market-chart" ref={figure}>
    <svg viewBox={`0 0 ${chartWidth} ${chartHeight}`} role="img" aria-label="Adjustable candlestick and volume chart" onPointerMove={(event) => {
      const rect = event.currentTarget.getBoundingClientRect();
      const cursor = (event.clientX - rect.left) * chartWidth / rect.width;
      setSelected(Math.min(candles.length - 1, Math.max(0, Math.floor((cursor - left) / step))));
    }} onPointerLeave={() => setSelected(null)}>
      {ticks.map((tick) => <g key={tick}>
        <line className="chart-gridline" x1={left} x2={right} y1={priceY(tick)} y2={priceY(tick)} />
        <text x={right + 10} y={priceY(tick) + 4}>{px(tick)}</text>
      </g>)}
      <line className="chart-gridline" x1={left} x2={right} y1={volumeBottom} y2={volumeBottom} />
      {hasVolume && <text x={right + 10} y={volumeTop + 9}>Volume</text>}
      {candles.map((c, i) => {
        const bodyTop = priceY(Math.max(c.open, c.close));
        const bodyHeight = Math.max(.7, Math.abs(priceY(c.open) - priceY(c.close)));
        const height = c.volume != null && volumeMax > 0 ? (volumeBottom - volumeTop) * c.volume / volumeMax : 0;
        return <g key={c.time} className={c.close >= c.open ? "candle-up" : "candle-down"}>
          <line x1={x(i)} x2={x(i)} y1={priceY(c.high)} y2={priceY(c.low)} />
          <rect className="candle-body" x={x(i) - width / 2} y={bodyTop} width={width} height={bodyHeight} />
          {height > 0 && <rect className="volume-bar" x={x(i) - width / 2} y={volumeBottom - height} width={width} height={height} />}
        </g>;
      })}
      {Object.entries(overlays).map(([name, values], i) => <polyline key={name} aria-label={name} fill="none"
        className={`indicator-overlay overlay-${i % 4}`} points={values.map((value, n) => value == null ? "" : `${x(n)},${priceY(value)}`).join(" ")} />)}
      <line className="chart-cursor" x1={x(index)} x2={x(index)} y1={priceTop} y2={volumeBottom} />
      {dates.map((i, j) => <text key={i} x={x(i)} y={chartHeight - 6} textAnchor={j === 0 ? "start" : j === dates.length - 1 ? "end" : "middle"}>{day.format(candles[i].time * 1000)}</text>)}
    </svg>
    <figcaption>
      <div className="bar-data"><time dateTime={new Date(bar.time * 1000).toISOString()}>{day.format(bar.time * 1000)} · UTC</time>
        {([["Open", bar.open], ["High", bar.high], ["Low", bar.low], ["Close", bar.close]] as const).map(([name, value]) =>
          <span key={name}>{name} <strong>{px(value)}</strong></span>,
        )}
        <span>Volume <strong>{num(bar.volume, 0)}</strong></span>
      </div>
      {!hasVolume && <p className="dim">Volume was not supplied for this range.</p>}
      <p className="candle-key">Outlined candles close at or above their open. Filled candles close lower.</p>
      <label className="chart-scrubber">Inspect bar <input type="range" min={0} max={candles.length - 1} value={index}
        aria-valuetext={`${day.format(bar.time * 1000)}, close ${px(bar.close)}`} onChange={(e) => setSelected(e.target.valueAsNumber)} /></label>
    </figcaption>
  </figure>;
}
