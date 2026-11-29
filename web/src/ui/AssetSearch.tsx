import { useDeferredValue, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Loading } from "./components";
import { analysisPath } from "../lib/analysis";
import { useApi } from "../lib/api";
import { assetPath, type Instrument, type SearchResults } from "../lib/market";
import { label } from "../lib/report";
import { Icon } from "./Icon";

export default function AssetSearch({ action = "explore", close, autofocus = false }: {
  action?: "explore" | "analysis";
  close?: () => void;
  autofocus?: boolean;
}) {
  const nav = useNavigate();
  const id = useId();
  const field = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [remote, setRemote] = useState(false);
  const input = useDeferredValue(query.trim());
  const result = useApi<SearchResults>(`/tickers/search?remote=${remote}&q=${encodeURIComponent(input)}`);
  const symbols = result.data?.results ?? [];
  const direct = result.data?.normalized_query;
  const exact = symbols.find((item) => item.symbol === direct) ?? (symbols.length === 1 ? symbols[0] : undefined);
  const path = action === "analysis" ? analysisPath : assetPath;

  useEffect(() => {
    if (autofocus) field.current?.focus();
  }, [autofocus]);

  const stateFor = (instrument?: Instrument) => instrument ? { instrument } : undefined;
  function submit(event: FormEvent) {
    event.preventDefault();
    const symbol = exact?.symbol ?? direct;
    if (!symbol || result.loading || input !== query.trim()) return;
    nav(path(symbol), { state: stateFor(exact) });
    close?.();
  }
  return <div className="asset-search">
    <form onSubmit={submit}>
      <label className="field-label" htmlFor={id}>Find an asset</label>
      <div className="search-controls">
        <input ref={field} id={id} type="search" autoComplete="off" value={query} maxLength={100}
          placeholder="Ticker or company name" onChange={(event) => { setQuery(event.target.value); setRemote(false); }} />
        <button type="submit" disabled={!(direct || exact) || result.loading || input !== query.trim()}>
          {action === "analysis" ? "Choose asset" : "Open ticker"}
        </button>
        {result.data?.data_mode === "live" && <button type="button" disabled={input.length < 2 || result.loading}
          onClick={() => remote ? result.reload() : setRemote(true)}>Search Yahoo Finance</button>}
      </div>
    </form>
    <Loading loading={result.loading} error={result.error} retry={result.reload} />
    {result.data?.remote_status === "unavailable" && <p className="workspace-notice">Yahoo Finance search is unavailable. You can still open a ticker.</p>}
    {result.data && <>
      <h2>{input ? "Matching assets" : "Browse assets"}</h2>
      {symbols.length ? <ul className="discovery-results">
        {symbols.map((item) => <li key={item.symbol}><Link to={path(item.symbol)} state={stateFor(item)} onClick={close}>
          <strong>{item.symbol}</strong><span>{item.name}</span><small>{label(item.asset_type)}</small><Icon name="arrow" size={16} />
        </Link></li>)}
      </ul> : <p className="dim" role="status">No matching assets. Enter an exact ticker to check whether data is available.</p>}
    </>}
  </div>;
}
