"""Experiments: a config hash of everything that can change results (ported from Funny Oracle
`core/experiments.py`; same canonical JSON and hash function).

Changing any parameter — pipeline, plugin id@version and resolved params, prompt ids, models per role, provider,
think preset, temperature, settings, effective model cutoffs — gives a new hash → a new experiment, so metrics are
never mixed across configurations.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.store import connect


def canonical(cfg: dict[str, Any]) -> str:
    return json.dumps(cfg, sort_keys=True, separators=(",", ":"), default=str)


def config_hash(cfg: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(cfg).encode("utf-8")).hexdigest()[:16]


def get_or_create(cfg: dict[str, Any], note: str = "", path: Path | str | None = None) -> int:
    h = config_hash(cfg)
    with connect(path) as conn:
        row = conn.execute("SELECT id FROM experiments WHERE config_hash = ? ORDER BY id LIMIT 1", (h,)).fetchone()
        if row:
            return int(row[0])
        cur = conn.execute("INSERT INTO experiments (created_at, config_hash, config_json, note) VALUES (?,?,?,?)",
                           (datetime.now(timezone.utc).isoformat(timespec="seconds"), h, canonical(cfg), note))
        return int(cur.lastrowid)


def get(exp_id: int, path: Path | str | None = None) -> dict | None:
    with connect(path) as conn:
        row = conn.execute("SELECT * FROM experiments WHERE id = ?", (exp_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["config"] = json.loads(d.pop("config_json"))
    return d


def list_all(path: Path | str | None = None) -> list[dict]:
    with connect(path) as conn:
        rows = conn.execute("SELECT id, created_at, config_hash, note FROM experiments ORDER BY id").fetchall()
    return [dict(r) for r in rows]


# --- what goes into the hash ------------------------------------------------------------------------------------

def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def resolve_params(manifest, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Plugin defaults merged with pipeline/run overrides, validated against the plugin's params_schema."""
    from jsonschema import Draft202012Validator

    params = _merge(manifest.default_params(), overrides or {})
    errors = sorted(Draft202012Validator(manifest.params_schema).iter_errors(params), key=lambda e: list(e.path))
    if errors:
        e = errors[0]
        where = ".".join(str(p) for p in e.path) or "<root>"
        raise ValueError(f"{manifest.kind} {manifest.id}: params.{where}: {e.message}")
    return params


def plugin_entry(plugin, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """id@version + fully resolved params: changing a threshold or bumping a version changes the hash."""
    m = plugin.manifest
    return {"kind": m.kind, "id": m.id, "version": m.version, "params": resolve_params(m, overrides)}


def experiment_config(*, pipeline: dict[str, Any], plugins: list[tuple[Any, dict[str, Any] | None]],
                      settings: dict[str, Any], models: dict[str, Any], provider: str,
                      cutoffs: dict[str, Any] | None = None, prompts: dict[str, str] | None = None,
                      think_preset: str | None = None, temperature: float | None = None) -> dict[str, Any]:
    """Everything that can change results (ARCHITECTURE §7). `plugins`: (Plugin, overrides) for every plugin the
    run uses; `cutoffs`: effective knowledge cutoffs incl. MODEL_CUTOFFS overrides (D8)."""
    entries = sorted((plugin_entry(p, o) for p, o in plugins), key=lambda e: (e["kind"], e["id"]))
    return {"pipeline": pipeline, "plugins": entries, "settings": settings, "models": models, "provider": provider,
            "cutoffs": cutoffs or {}, "prompts": prompts or {}, "think_preset": think_preset,
            "temperature": temperature}
