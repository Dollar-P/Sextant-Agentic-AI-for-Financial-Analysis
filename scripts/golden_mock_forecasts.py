"""Record the forecasts of fixed-seed offline mock runs (tests/fixtures/golden/mock_forecasts.json).

Used to prove that changes which must not alter results (e.g. stage snapshots) leave forecasts identical.
    python scripts/golden_mock_forecasts.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
CASES = [("NVDA", "swing", "1M"), ("BTC-USD", "swing", "1W"), ("GC=F", "swing", "3M"), ("BTC-USD", "scalp", "15m")]
OUT = ROOT / "tests" / "fixtures" / "golden" / "mock_forecasts.json"


def run_cases() -> dict:
    import core.data as data
    from core.data.fixture_transport import FixtureTransport
    from core.pipeline import run_pipeline

    data.set_transport(FixtureTransport(ROOT / "tests" / "fixtures" / "sources"))
    out = {}
    for t, m, h in CASES:
        ctx = asyncio.run(run_pipeline(f"{m}_default", t, h, provider="mock", seed=11, save=False))
        out[f"{t}|{m}|{h}"] = {fid: v[0].model_dump(mode="json") for fid, v in sorted(ctx.forecasts.items())}
    return out


if __name__ == "__main__":
    os.environ["SEXTANT_DB"] = str(Path(tempfile.mkdtemp()) / "golden.db")
    os.environ.pop("FRED_API_KEY", None)
    OUT.write_text(json.dumps(run_cases(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
