"""Data quality flags: stale data, missing bars, zero volume, no data.

Ported from Funny Oracle `core/data_quality.py`. The logic is unchanged, and the old constants are now params
with the same defaults. In Funny Oracle a flag forced FLAT in the Signal Engine. In Sextant the flags are stored
and shown, with no confidence change (MIGRATION D5). Checks look only at bars that existed at decision time.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput

_INTERVAL_MIN = {"1m": 1, "2m": 2, "5m": 5, "15m": 15, "30m": 30, "60m": 60, "90m": 90, "1h": 60, "1d": 1440,
                 "1wk": 7 * 1440}
DEFAULTS = {"daily_max_age_days": {"stock": 4, "gold": 4, "crypto": 2}, "intraday_max_age_steps": 3,
            "tail_bars": 31, "crypto_missing_ratio": 0.10, "daily_gap_days": 5, "weekly_gap_days": 15,
            "zero_volume_bars": 3}


def _us_session_now(now: datetime) -> bool:
    """Rough NYSE regular-hours test (13:30–21:00 UTC covers both DST states, weekdays)."""
    return now.weekday() < 5 and (13, 30) <= (now.hour, now.minute) < (21, 0)


def check(df: pd.DataFrame | None, mode: str, interval: str, asset_type: str,
          now: datetime | None = None, params: dict | None = None) -> list[str]:
    """Return the list of data-quality flags (empty = OK)."""
    p = {**DEFAULTS, **(params or {})}
    if df is None or len(df) == 0:
        return ["no_data"]
    now = now or datetime.now(timezone.utc)
    flags: list[str] = []
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    last = idx[-1].to_pydatetime()
    step = timedelta(minutes=_INTERVAL_MIN.get(interval, 1440))
    age = now - last
    max_age = {k: timedelta(days=v) for k, v in p["daily_max_age_days"].items()}

    if interval in ("1d", "1wk"):
        if age > max_age.get(asset_type, timedelta(days=4)) + (step if interval == "1wk" else timedelta(0)):
            flags.append("stale")
    else:  # intraday: one bar of tolerance on top of the bar itself (open time + 2 intervals)
        market_open = asset_type == "crypto" or _us_session_now(now)
        if market_open and age > p["intraday_max_age_steps"] * step:
            flags.append("stale")

    tail = idx[-p["tail_bars"]:]
    if len(tail) >= 2:
        gaps = pd.Series(tail[1:] - tail[:-1])
        if asset_type == "crypto":
            missing = int(sum(max(0, round(g / step) - 1) for g in gaps))
            expected = len(tail) - 1 + missing
            if expected and missing / expected > p["crypto_missing_ratio"]:
                flags.append("missing_bars")
        elif interval in ("1d", "1wk"):
            limit = timedelta(days=p["daily_gap_days"] if interval == "1d" else p["weekly_gap_days"])
            if (gaps > limit).any():
                flags.append("missing_bars")

    if "Volume" in df.columns and asset_type in ("stock", "crypto"):
        vol = df["Volume"].tail(p["zero_volume_bars"])
        if len(vol) and (vol.fillna(0) <= 0).all():
            flags.append("zero_volume")
    return flags


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    return AlgoOutput(flags=check(c.get("bars"), c["mode"], c["interval"], c["asset_type"], c.get("now"), params))
