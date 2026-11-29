"""Make golden outputs from the Funny Oracle code, for byte-equality tests (read-only use of the old repo).

    python scripts/golden_from_funny_oracle.py [path-to-funny-oracle]

Writes tests/fixtures/golden/{compute_all,simulate}.json:
- compute_all: old `mcp_server/indicators.compute_all` on the recorded OHLCV fixtures (loaded through Sextant's
  fetch_ohlcv, as the live tool would) plus a synthetic series; stored as the exact JSON string the old tool
  produced.
- simulate: old `quant/montecarlo.simulate` for fixed seeds.

The old repo is never written: bytecode writing is off, nothing is installed, and the old `config.py` is replaced
by a stub module (so the old .env is never loaded). Run under the same Python/pandas/numpy as the tests.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
OLD = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\funny-price-prediction-project").resolve()
OUT = ROOT / "tests" / "fixtures" / "golden"
CASES = [("NVDA", "1d"), ("BTC-USD", "1d"), ("GC=F", "1d"), ("BTC-USD", "1wk"), ("BTC-USD", "1h"), ("BTC-USD", "1m")]
MC = [(100.0, 0.02, 21, 0.0, 1), (100.0, 0.02, 21, 1.0, 2), (50.0, 0.01, 15, 0.37, 4), (63000.0, 0.0012, 15, -0.2, 7),
      (2650.5, 0.011, 63, 0.8, 11)]


def _old_indicators():
    spec = importlib.util.spec_from_file_location("fo_indicators", OLD / "mcp_server" / "indicators.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def synthetic(n=300, seed=0):
    """tests/test_mcp_tools.py::_synthetic of Funny Oracle."""
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    idx = pd.date_range("2024-01-01", periods=n, freq="D", tz="UTC")
    return pd.DataFrame({"Open": close, "High": close * 1.01, "Low": close * 0.99, "Close": close,
                         "Volume": rng.integers(1e5, 1e6, n)}, index=idx)


def compute_all_goldens() -> dict:
    import os

    os.environ["SEXTANT_DB"] = str(Path(tempfile.mkdtemp()) / "golden.db")
    sys.path.insert(0, str(ROOT))
    import core.data as data
    from core.data.fixture_transport import FixtureTransport

    data.set_transport(FixtureTransport(ROOT / "tests" / "fixtures" / "sources"))
    ind = _old_indicators()
    out = {}
    for t, iv in CASES:
        df = data.fetch_ohlcv(t, iv)
        out[f"{t}|{iv}"] = json.dumps(ind.compute_all(df), separators=(",", ":"))
    out["synthetic|1d"] = json.dumps(ind.compute_all(synthetic()), separators=(",", ":"))
    return out


SIM_CHILD = r"""
import json, sys, types
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
cfg = types.ModuleType("config"); cfg.LAMBDA = 0.5; cfg.MC_PATHS = 10_000; cfg.MIN_HORIZON_RETURNS = 30
sys.modules["config"] = cfg
from quant.montecarlo import simulate
out = []
for price, sigma, steps, s, seed in json.loads(sys.argv[2]):
    out.append(simulate(price, sigma, steps, s, seed=seed, step_label="1d").model_dump())
print(json.dumps(out))
"""


def simulate_goldens() -> list:
    r = subprocess.run([sys.executable, "-B", "-c", SIM_CHILD, str(OLD), json.dumps(MC)], capture_output=True,
                       text=True, check=True, cwd=tempfile.gettempdir())
    res = json.loads(r.stdout)
    return [{"args": dict(zip(("price_now", "sigma", "steps", "s_final", "seed"), a)), "forecast": f}
            for a, f in zip(MC, res)]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    import numpy
    import pandas

    meta = {"source": f"Funny Oracle at {OLD.name} (read-only)", "pandas": pandas.__version__,
            "numpy": numpy.__version__, "python": sys.version.split()[0]}
    (OUT / "compute_all.json").write_text(json.dumps({"meta": meta, "cases": compute_all_goldens()}, indent=1) + "\n",
                                          encoding="utf-8")
    (OUT / "simulate.json").write_text(json.dumps({"meta": meta, "cases": simulate_goldens()}, indent=1) + "\n",
                                       encoding="utf-8")
    print("wrote", OUT / "compute_all.json", OUT / "simulate.json")
