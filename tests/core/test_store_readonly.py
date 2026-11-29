"""core.store read-only extension point: connect(readonly=True) and readonly_scope()."""
from __future__ import annotations

import hashlib
import sqlite3

import pytest

from core import experiments, store


def _sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_readonly_connect_reads_and_refuses_writes(fresh_db):
    exp = experiments.get_or_create({"a": 1})
    before = _sha(fresh_db)
    with store.connect(readonly=True) as conn:
        assert conn.execute("SELECT id FROM experiments").fetchone()[0] == exp
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("INSERT INTO experiments (created_at, config_hash, config_json) VALUES ('x','y','{}')")
    assert _sha(fresh_db) == before


def test_readonly_connect_never_creates_a_file(tmp_path):
    missing = tmp_path / "nope.db"
    with pytest.raises(sqlite3.OperationalError):
        with store.connect(missing, readonly=True):
            pass
    assert not missing.exists()


def test_readonly_scope_covers_default_readers(fresh_db):
    exp = experiments.get_or_create({"b": 2})
    before = _sha(fresh_db)
    with store.readonly_scope():
        assert experiments.get(exp)["config"] == {"b": 2}
        with pytest.raises(sqlite3.OperationalError):
            experiments.get_or_create({"c": 3})          # a write inside the scope fails loudly
        assert store.cached("k", 60, lambda: {"v": 1}) == {"v": 1}   # cache miss recomputes, never stores
        assert store.cache_get("k") is None
    assert _sha(fresh_db) == before
    assert store.cached("k", 60, lambda: {"v": 2}) == {"v": 2}       # outside the scope the cache works again
    assert store.cache_get("k") == {"v": 2}


def test_readonly_scope_cache_without_db(tmp_path, monkeypatch):
    monkeypatch.setenv("SEXTANT_DB", str(tmp_path / "absent.db"))
    with store.readonly_scope():
        assert store.cached("k", 60, lambda: 5) == 5
    assert not (tmp_path / "absent.db").exists()
