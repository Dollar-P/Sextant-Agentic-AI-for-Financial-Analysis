"""get_indicators: a feature bundle. It runs the indicator feature plugins on one bar series and lays their outputs
out exactly as Funny Oracle's `indicators.compute_all` did (layout `compute_all_v1`), so ported prompts work
unchanged. `compute_bundle(df)` is also used by `quant_only` and the backtester (via the registry)."""
from __future__ import annotations

import asyncio
from typing import Any

import pandas as pd

from core.asset import normalize
from core.contracts import AlgoInputs, Provenance, SourceResult
from core.stats import rnum as _r

FEATURES = ("rsi", "macd", "sma", "ema", "bollinger", "atr", "volume_zscore", "support_resistance")


def _registry():
    from core.registry import default_registry

    return default_registry()


def feature_outputs(df: pd.DataFrame, interval: str = "1d", registry=None) -> dict[str, dict]:
    """Every bundle feature's raw (unrounded) outputs, keyed by feature id, signal_labels last."""
    reg = registry or _registry()
    inputs = AlgoInputs(bars_by_interval={interval: df}, context={"interval": interval})
    out: dict[str, dict] = {}
    for fid in FEATURES:
        p = reg.get("feature", fid)
        if p is None:
            raise RuntimeError(f"feature plugin {fid!r} is not loaded")
        out[fid] = p.module.compute(inputs, p.manifest.default_params()).values
    lab = reg.get("feature", "signal_labels")
    if lab is None:
        raise RuntimeError("feature plugin 'signal_labels' is not loaded")
    ctx = {"interval": interval, "last": float(df["Close"].iloc[-1]), "features": out}
    out["signal_labels"] = lab.module.compute(AlgoInputs(context=ctx), lab.manifest.default_params()).values
    return out


def compute_bundle(df: pd.DataFrame, interval: str = "1d", registry=None) -> dict:
    """Layout compute_all_v1 (key order and rounding identical to the old compute_all)."""
    if len(df) < 30:
        raise ValueError(f"need at least 30 bars, got {len(df)}")
    f = feature_outputs(df, interval, registry)
    last = float(df["Close"].iloc[-1])
    sma, sr = f["sma"], f["support_resistance"]
    levels = {"support": sr["support"], "resistance": sr["resistance"]}
    return {
        "last": _r(last),
        "signals": f["signal_labels"],
        "rsi14": _r(f["rsi"]["rsi"], 1),
        "macd": {"line": _r(f["macd"]["line"]), "signal": _r(f["macd"]["signal"]), "hist": _r(f["macd"]["hist"])},
        "sma": {f"sma{p}": _r(sma[f"sma{p}"]) for p in (20, 50, 200)},
        "pct_vs_sma": {f"sma{p}": _r((last / sma[f"sma{p}"] - 1) * 100, 2) if sma[f"sma{p}"] else None
                       for p in (20, 50, 200)},
        "ema": {f"ema{p}": _r(f["ema"][f"ema{p}"]) for p in (12, 26)},
        "bollinger": {"upper": _r(f["bollinger"]["upper"]), "mid": _r(f["bollinger"]["mid"]),
                      "lower": _r(f["bollinger"]["lower"]), "pct_b": _r(f["bollinger"]["pct_b"], 2)},
        "atr14": _r(f["atr"]["atr14"]),
        "atr_pct": _r(f["atr"]["atr14"] / last * 100, 2),
        "volume_z20": _r(f["volume_zscore"]["volume_z20"], 2),
        "levels": {k: [_r(x) for x in v] for k, v in levels.items()},
        "pct_to_nearest": {"support": _r((levels["support"][0] / last - 1) * 100, 2),
                           "resistance": _r((levels["resistance"][0] / last - 1) * 100, 2)},
        "bars_used": len(df),
    }


async def run(params: dict[str, Any], ctx) -> SourceResult:
    now = ctx.now()
    t, iv = params["ticker"], params["interval"]
    prov = Provenance(source_id="yfinance", url=f"https://finance.yahoo.com/quote/{normalize(t)}/history",
                      fetched_at=now, params=params, point_in_time=True)
    try:
        df = await asyncio.to_thread(ctx.data.fetch_ohlcv, t, iv)
        prov.as_of = df.index[-1].to_pydatetime()
        out = compute_bundle(df, iv)
        return SourceResult(data={"ticker": normalize(t), "interval": iv, "last_bar": df.index[-1].isoformat(), **out},
                            provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
