"""core/asset.py (new tests: Funny Oracle had none), core/experiments.py (ported test), core/events.py (ported
EventSink tests), core/store.py (new)."""
from __future__ import annotations

import asyncio
import sqlite3

import pytest

from core import experiments, store
from core.asset import classify, coingecko_id, normalize
from core.events import EVENT_TYPES, EventSink


# --- asset -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ticker,norm,kind", [
    ("nvda", "NVDA", "stock"), (" BTC ", "BTC-USD", "crypto"), ("eth", "ETH-USD", "crypto"),
    ("SOL-USD", "SOL-USD", "crypto"), ("DOGE-USDT", "DOGE-USDT", "crypto"), ("gold", "GC=F", "gold"),
    ("GLD", "GLD", "gold"), ("XAUUSD=X", "XAUUSD=X", "gold"), ("^GSPC", "^GSPC", "stock"), ("AVAX", "AVAX", "crypto"),
])
def test_normalize_and_classify(ticker, norm, kind):
    assert normalize(ticker) == norm
    assert classify(ticker) == kind


def test_coingecko_id():
    assert coingecko_id("BTC-USD") == "bitcoin" and coingecko_id("avax") == "avalanche-2"
    assert coingecko_id("some-coin") == "some-coin"


# --- experiments (tests/pro/test_p1_foundation.py::test_experiments_hash_and_idempotence) --------------------

def test_experiments_hash_and_idempotence(fresh_db):
    a = {"prompt_version": "v2", "models": {"analyst": "x"}, "risk": {"r": 0.005}}
    b = {"risk": {"r": 0.005}, "models": {"analyst": "x"}, "prompt_version": "v2"}
    assert experiments.config_hash(a) == experiments.config_hash(b)
    i = experiments.get_or_create(a)
    assert experiments.get_or_create(b) == i
    assert experiments.get_or_create({**a, "risk": {"r": 0.004}}) != i
    assert experiments.get(i)["config"] == a


def test_hash_function_is_the_funny_oracle_one():
    # same canonical JSON and sha256[:16] as Funny Oracle core/experiments.py
    assert experiments.canonical({"b": 1, "a": [1, 2]}) == '{"a":[1,2],"b":1}'
    assert experiments.config_hash({}) == "44136fa355b3678a"


# --- events (tests/test_events.py::test_event_sink_rejects_unknown_type + sink behaviour) ----------------------

def test_event_sink_rejects_unknown_type():
    async def cb(ev):
        pass

    sink = EventSink(cb, "r1")
    with pytest.raises(ValueError):
        asyncio.run(sink.emit("quant"))           # renamed to "forecast"


def test_event_sink_numbers_events_and_survives_broken_callbacks():
    got: list[dict] = []

    async def cb(ev):
        got.append(ev)
        if ev["type"] == "stage":
            raise RuntimeError("subscriber bug")

    sink = EventSink(cb, "r1")
    for t in ("run_started", "stage", "forecast", "feature_done", "check_flag"):
        asyncio.run(sink.emit(t, x=1))
    assert [e["seq"] for e in got] == [1, 2, 3, 4, 5] and got[0]["run_id"] == "r1" and got[2]["x"] == 1
    assert {"forecast", "feature_done", "check_flag"} <= set(EVENT_TYPES) and "quant" not in EVENT_TYPES
    asyncio.run(EventSink(None).emit("not_even_checked"))    # no callback → no-op


# --- store -----------------------------------------------------------------------------------------------------

def test_schema_has_every_table(fresh_db):
    with store.connect() as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        run_cols = {r[1] for r in conn.execute("PRAGMA table_info(runs)")}
    assert set(store.TABLES) <= names
    assert {"tags_json", "seed", "experiment_id", "as_of", "degraded_json"} <= run_cols
    assert store.db_path() == fresh_db


def test_cache_ttl_and_errors_not_cached(fresh_db):
    calls = []

    def ok():
        calls.append(1)
        return {"v": 1}

    assert store.cached("k", 60, ok) == {"v": 1} and store.cached("k", 60, ok) == {"v": 1} and len(calls) == 1
    assert store.cached("e", 60, lambda: {"error": "boom"}) == {"error": "boom"}
    assert store.cache_get("e") is None
    store.cache_set("old", 1, -1)
    assert store.cache_get("old") is None


def test_experiment_hash_is_unique_in_the_store(fresh_db):
    experiments.get_or_create({"a": 1})
    with store.connect() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO experiments (created_at, config_hash, config_json) VALUES ('t', ?, '{}')",
                     (experiments.config_hash({"a": 1}),))


# --- plugin params are part of the experiment hash ---------------------------------------------------------------

def _dq_config(overrides=None, version=None):
    from core import registry

    p = registry.load().get("check", "data_quality")
    if version:
        p = registry.Plugin(p.kind, p.id, p.path, p.manifest.model_copy(update={"version": version}), p.module)
    return experiments.experiment_config(pipeline={"id": "swing_default"}, plugins=[(p, overrides)],
                                         settings={"forecast": {"lambda": 0.5}}, models={"analyst": "m"},
                                         provider="gemini")


def test_plugin_params_and_versions_change_the_hash():
    base = experiments.config_hash(_dq_config())
    assert experiments.config_hash(_dq_config({})) == base                       # defaults == no overrides
    entry = _dq_config()["plugins"][0]
    assert entry["id"] == "data_quality" and entry["params"]["daily_max_age_days"]["crypto"] == 2
    looser = _dq_config({"daily_max_age_days": {"crypto": 5}})                   # one threshold changed
    assert looser["plugins"][0]["params"]["daily_max_age_days"] == {"stock": 4, "gold": 4, "crypto": 5}
    assert experiments.config_hash(looser) != base
    assert experiments.config_hash(_dq_config({"tail_bars": 32})) != base
    assert experiments.config_hash(_dq_config(version="1.0.1")) != base          # version bump
    # an explicit override equal to the default is the same experiment
    assert experiments.config_hash(_dq_config({"tail_bars": 31})) == base


def test_invalid_params_are_refused_before_hashing():
    with pytest.raises(ValueError, match="params.crypto_missing_ratio"):
        _dq_config({"crypto_missing_ratio": 2})                                  # maximum 1
