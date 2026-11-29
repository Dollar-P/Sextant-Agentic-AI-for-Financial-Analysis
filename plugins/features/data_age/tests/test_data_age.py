from pathlib import Path

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand():
    ctx = {"now": "2026-11-28T12:00:00+00:00", "horizon_minutes": 60,
           "as_of": {"get_price_history": "2026-11-28T11:30:00+00:00", "get_macro": "2026-11-25T00:00:00Z",
                     "get_news": None}}
    v = algo.compute(AlgoInputs(context=ctx), {}).values
    assert v["age_hours"] == {"get_macro": 84.0, "get_price_history": 0.5}
    assert v["freshness"] == {"get_macro": "stale_vs_horizon", "get_price_history": "fresh"} and v["any_stale"] is True
