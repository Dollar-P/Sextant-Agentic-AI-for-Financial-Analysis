"""Volume z-score, ported unchanged from Funny Oracle mcp_server/indicators.py::volume_zscore."""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput


def volume_zscore(volume: pd.Series, period: int = 20) -> pd.Series:
    mean = volume.rolling(period).mean()
    sd = volume.rolling(period).std(ddof=0)
    return (volume - mean) / sd.replace(0, np.nan)


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    vol = inputs.bars(inputs.context.get("interval", "1d"))["Volume"]
    vz = volume_zscore(vol, params["period"]).iloc[-1] if vol.sum() > 0 else None   # e.g. FX/index series
    return AlgoOutput(values={"volume_z20": None if vz is None else float(vz)})
