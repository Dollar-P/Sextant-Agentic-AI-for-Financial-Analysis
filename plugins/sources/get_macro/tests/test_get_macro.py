"""Ported from Funny Oracle tests/test_mcp_tools.py (live → recorded fixtures; assertions unchanged)."""
import json

import pytest


def _ok(res: dict) -> dict:
    assert "as_of" in res
    assert res.get("error") is None, res.get("error")
    assert res["data"] is not None
    size = len(json.dumps(res, separators=(",", ":")))
    assert size <= 2048 + 256, f"response too large: {size} bytes"
    return res["data"]


TICKERS = ["NVDA", "BTC-USD", "GC=F"]

def test_macro(call):
    d = _ok(call("get_macro"))
    for k in ("DGS10", "DFII10", "VIX", "DXY"):
        assert k in d and d[k]["value"] is not None, k
    assert d["CPI_YOY"] == {"value": None, "date": "2026-10-01", "unit": "%",
                            "comparison_month": "2025-10-01", "status": "comparison_month_missing"}
    assert d["DGS10"]["chg_1m_unit"] == "pp"
    assert d["VIX"]["chg_1m_unit"] == "%"


def test_macro_computes_yoy_when_both_months_are_observed(call, monkeypatch):
    import pandas as pd
    from core import data

    original = data.fetch_fred_series
    observations = pd.Series([100.0, 103.5], index=pd.to_datetime(["2025-10-01", "2026-10-01"]))
    monkeypatch.setattr(data, "fetch_fred_series", lambda series: observations if series == "CPIAUCSL" else original(series))
    cpi = _ok(call("get_macro"))["CPI_YOY"]
    assert cpi["value"] == 3.5 and cpi["status"] == "observed"


def test_macro_provenance_url_never_carries_a_key(call):
    _, res, _ = call.full("get_macro")
    assert res.provenance.url == "https://fred.stlouisfed.org/" and "api_key" not in json.dumps(res.model_dump(mode="json"))
    assert res.provenance.as_of is not None


def test_unknown_argument_is_refused(call):
    res = call("get_macro", series="X")
    assert res["data"] is None and "invalid arguments" in res["error"]
