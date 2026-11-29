import { dt, httpUrl, num, px, share } from "../lib/format";
import { label } from "../lib/report";

const fields: Record<string, string> = {
  last: "Latest close", last_bar: "Last bar", first_bar: "First bar", n_bars: "Bar count", bars: "Bars",
  price: "Price", price_now: "Recorded input price", sigma_per_step: "Volatility per step",
  sigma_source: "Volatility lookback", market_cap: "Market capitalization", pe_trailing: "Trailing P/E",
  pe_forward: "Forward P/E", pb: "Price-to-book ratio", book_value: "Book value per share",
  eps_trailing: "Trailing earnings per share", revenue_growth: "Revenue growth", profit_margin: "Profit margin",
  gross_margin: "Gross margin", operating_margin: "Operating margin", roe: "Return on equity", rsi14: "RSI (14 periods)",
  macd: "MACD", sma: "Simple moving averages", sma20: "20-period SMA", sma50: "50-period SMA", sma200: "200-period SMA",
  ema: "Exponential moving averages", chg_pct_period: "Change over lookback", chg_pct_last_bar: "Change since preceding bar",
  stdev_logret_per_bar: "Log-return volatility per bar", count: "Items saved", ticker: "Ticker", eps: "Earnings per share",
  revenue_growth_yoy: "Revenue growth · YoY", earnings_growth_yoy: "Earnings growth · YoY",
  ev_to_ebitda: "EV / EBITDA", price_to_book: "Price / book", price_to_sales: "Price / sales",
  "52w_high": "52-week high", "52w_low": "52-week low", num_analysts: "Number of analysts",
  analyst_target_mean: "Average analyst price target", analyst_target_low: "Lowest analyst price target", analyst_target_high: "Highest analyst price target",
  DGS10: "US 10-year Treasury yield", FEDFUNDS: "Federal funds rate", T10Y2Y: "US 10-year / 2-year yield spread",
  DFII10: "US 10-year real yield", CPI_YOY: "US CPI year-over-year", DXY: "US Dollar Index", VIX: "Volatility Index",
  chg_1m: "1-month change", chg_1m_pct: "1-month change", comparison_month: "Comparison month",
};

export function financialLabel(key: string): string {
  return Object.hasOwn(fields, key) ? fields[key] : label(key);
}

export function financialValue(value: number, key: string): string {
  if (["last", "price", "price_now", "book_value", "eps_trailing", "graham_fair_value", "52w_high", "52w_low"].includes(key) || key.startsWith("analyst_target_")) return px(value);
  if (key.startsWith("chg_pct_") || ["chg_1m_pct", "dividend_yield", "debt_to_equity"].includes(key)) return `${num(value, 2)}%`;
  if (key === "chg_1m") return `${num(value, 2)} pp`;
  if (["sigma_per_step", "stdev_logret_per_bar", "gross_margin", "operating_margin", "profit_margin", "roe", "revenue_growth_yoy",
    "earnings_growth_yoy"].includes(key)) return share(value, 2);
  if (key === "market_cap" && Math.abs(value) >= 1e6) return new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 }).format(value);
  return num(value, Number.isInteger(value) || Math.abs(value) >= 1e6 ? 0 : Math.abs(value) < 1 ? 4 : 2);
}

export function ReadableValue({ value, field = "" }: { value: unknown; field?: string }) {
  if (value == null) return "Unavailable";
  if (Array.isArray(value)) return value.length ? <ul className="data-items">{value.map((item, i) => <li key={i}><ReadableValue value={item} field={field} /></li>)}</ul> : "None recorded";
  if (typeof value === "object") {
    if (record(value) && typeof value.date === "string" && "value" in value && ("unit" in value || Object.hasOwn(macroUnits, field))) {
      const unit = typeof value.unit === "string" ? value.unit : macroUnits[field];
      return <><div>{typeof value.value === "number" ? `${num(value.value, 2)}${unit === "%" ? "%" : unit === "pp" ? " pp" : ""}` : "Unavailable"}
        {typeof value.chg_1m === "number" && <small> · 1-month change {financialValue(value.chg_1m, "chg_1m")}</small>}
        {typeof value.chg_1m_pct === "number" && <small> · 1-month change {financialValue(value.chg_1m_pct, "chg_1m_pct")}</small>}
      </div><small>{value.date}</small>{value.status === "comparison_month_missing" &&
        <p className="workspace-notice">FRED comparison month {String(value.comparison_month).slice(0, 7)} is unavailable.</p>}</>;
    }
    const entries = Object.entries(value);
    return entries.length ? <dl className="financial-fields">{entries.map(([key, item]) =>
      <div key={key} className={key === "summary" || (Array.isArray(item) && item.some(record)) ? "financial-group" : undefined}>
        <dt>{financialLabel(key)}</dt><dd><ReadableValue value={item} field={key} /></dd>
      </div>,
    )}</dl> : "None recorded";
  }
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return <span title={String(value)}>{financialValue(value, field)}</span>;
  const text = String(value);
  const url = httpUrl(text);
  if (url) return <a href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a>;
  if (field === "relevance") return text === "issuer" ? "Issuer coverage" : "Market context";
  return /^(?:\d{4}-\d{2}-\d{2}T)/.test(text) ? dt(text) : text;
}

const macroUnits: Record<string, string> = { DGS10: "%", DFII10: "%", FEDFUNDS: "%", CPI_YOY: "%", T10Y2Y: "pp", DXY: "index", VIX: "index" };

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function SnapshotData({ payload }: { payload: unknown }) {
  const data = record(payload) && "data" in payload ? payload.data : payload;
  if (record(payload) && typeof payload.error === "string") return <p className="workspace-notice">{payload.error}</p>;
  if (data == null) return <p className="dim">No data was saved for this snapshot.</p>;
  if (record(data) && Array.isArray(data.bar_columns) && data.bar_columns.join(",") === "t,o,h,l,c,v" && Array.isArray(data.bars)) {
    const { bar_columns: _, bars, ...fields } = data;
    return <>
      <ReadableValue value={fields} />
      <h3>Saved price bars</h3>
      <div className="table-scroll" role="region" aria-label="Saved price bars" tabIndex={0}>
        <table className="report-table bars-table"><thead><tr><th>Time</th><th>Open</th><th>High</th><th>Low</th><th>Close</th><th>Volume</th></tr></thead>
          <tbody>{bars.filter(Array.isArray).map((row, i) => <tr key={i}><th scope="row">{String(row[0] ?? "—")}</th>
            {row.slice(1, 5).map((v, j) => <td key={j}>{px(v)}</td>)}<td>{num(row[5], 0)}</td></tr>)}</tbody>
        </table>
      </div>
    </>;
  }
  return <ReadableValue value={data} />;
}
