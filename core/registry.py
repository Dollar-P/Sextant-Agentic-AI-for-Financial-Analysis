"""Plugin registry: discover, validate and load plugins (ARCHITECTURE §4).

Layout: plugins/<kind dir>/<id>/plugin.yaml (agents: agent.yaml) and plugins/methods/<id>.md.
A plugin is loaded only if all of the following hold:
- its manifest validates against core/contracts.py and its folder name equals its id;
- its code file exists and exposes the right callable;
- it ships tests;
- for agents, the focus file has every asset section.
Otherwise it is *rejected* with a reason, listed but never used. Ids are unique per kind.
"""
from __future__ import annotations

import importlib.util
import inspect
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import yaml
from pydantic import ValidationError

from core import ROOT
from core.contracts import ASSET_TYPES, MANIFESTS, Manifest, MethodCard

PLUGINS_DIR = ROOT / "plugins"

KIND_DIRS: dict[str, str] = {
    "sources": "source", "features": "feature", "forecasters": "forecaster", "aggregators": "aggregator",
    "metrics": "metric", "checks": "check", "agents": "agent", "stages": "stage",
}
# code file and required callable per kind; async = must be a coroutine function
CODE: dict[str, tuple[str, str, bool]] = {
    "source": ("tool.py", "run", True), "feature": ("algo.py", "compute", False),
    "forecaster": ("algo.py", "compute", False), "aggregator": ("algo.py", "compute", False),
    "metric": ("algo.py", "compute", False), "check": ("algo.py", "compute", False),
    "stage": ("stage.py", "run", True),
}


@dataclass
class Plugin:
    kind: str
    id: str
    path: Path
    manifest: Manifest
    module: ModuleType | None = None      # None for agents (declarative)
    focus_text: str | None = None         # agents: the focus file

    @property
    def enabled(self) -> bool:
        return self.manifest.enabled

    @property
    def version(self) -> str:
        return self.manifest.version


@dataclass
class Rejected:
    path: Path
    kind: str
    reason: str
    id: str | None = None


@dataclass
class Registry:
    plugins: dict[str, dict[str, Plugin]] = field(default_factory=lambda: {k: {} for k in KIND_DIRS.values()})
    methods: dict[str, MethodCard] = field(default_factory=dict)
    rejected: list[Rejected] = field(default_factory=list)

    def get(self, kind: str, id_: str) -> Plugin | None:
        return self.plugins.get(kind, {}).get(id_)

    def all(self, enabled_only: bool = False) -> list[Plugin]:
        out = [p for k in self.plugins.values() for p in k.values()]
        return [p for p in out if p.enabled] if enabled_only else out

    def count(self) -> int:
        return len(self.all())


def import_plugin_file(path: Path, name: str | None = None) -> ModuleType:
    """Import a plugin code file by path under a unique module name (plugin folders are not packages)."""
    path = Path(path).resolve()
    name = name or "sextant_plugin_" + re.sub(r"\W", "_", str(path.relative_to(path.anchor)))
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot import {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return mod


def _fmt(e: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(x) for x in err['loc']) or '<root>'}: {err['msg']}" for err in e.errors())


def split_front_matter(text: str) -> tuple[dict[str, Any], str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, flags=re.S)
    if not m:
        raise ValueError("missing YAML front matter (--- ... ---)")
    meta = yaml.safe_load(m.group(1)) or {}
    if not isinstance(meta, dict):
        raise ValueError("front matter must be a mapping")
    return meta, m.group(2)


def focus_sections(text: str) -> dict[str, str]:
    """'## stock' / '## crypto' / '## gold' sections of a focus file (same regex as Funny Oracle focus_for)."""
    _, body = split_front_matter(text)
    return {k: v.strip() for k, v in re.findall(r"^## (\w+)\s*\n(.*?)(?=^## |\Z)", body, flags=re.S | re.M)}


def _has_tests(folder: Path) -> bool:
    t = folder / "tests"
    return t.is_dir() and any(t.glob("test_*.py"))


def load_plugin(folder: Path, kind: str) -> Plugin:
    """Validate and load one plugin folder; raises ValueError with a clear reason when invalid."""
    mf = folder / ("agent.yaml" if kind == "agent" else "plugin.yaml")
    if not mf.is_file():
        raise ValueError(f"missing {mf.name}")
    try:
        raw = yaml.safe_load(mf.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ValueError(f"{mf.name}: invalid YAML: {e}") from None
    if not isinstance(raw, dict):
        raise ValueError(f"{mf.name}: must be a mapping")
    if raw.get("kind") != kind:
        raise ValueError(f"{mf.name}: kind must be {kind!r} for a plugin under {folder.parent.name}/, "
                         f"got {raw.get('kind')!r}")
    try:
        manifest = MANIFESTS[kind].model_validate(raw)
    except ValidationError as e:
        raise ValueError(f"{mf.name}: {_fmt(e)}") from None
    if manifest.id != folder.name:
        raise ValueError(f"{mf.name}: id {manifest.id!r} must equal the folder name {folder.name!r}")
    if not _has_tests(folder):
        raise ValueError("no tests: every plugin needs tests/test_*.py")

    if kind == "agent" and manifest.focus is None:  # type: ignore[attr-defined]
        return Plugin(kind, manifest.id, folder, manifest)
    if kind == "agent":
        ff = folder / "focus" / f"{manifest.focus}.md"  # type: ignore[attr-defined]
        if not ff.is_file():
            raise ValueError(f"missing focus file focus/{manifest.focus}.md")  # type: ignore[attr-defined]
        text = ff.read_text(encoding="utf-8")
        try:
            sections = focus_sections(text)
        except ValueError as e:
            raise ValueError(f"focus/{ff.name}: {e}") from None
        missing = [a for a in ASSET_TYPES if not sections.get(a)]
        if missing:
            raise ValueError(f"focus/{ff.name}: missing or empty sections {['## ' + a for a in missing]}")
        return Plugin(kind, manifest.id, folder, manifest, focus_text=text)

    code, fn, is_async = CODE[kind]
    cf = folder / code
    if not cf.is_file():
        raise ValueError(f"missing {code}")
    try:
        mod = import_plugin_file(cf, f"sextant_plugins.{kind}.{manifest.id}")
    except Exception as e:  # noqa: BLE001 - any import failure is a rejection reason
        raise ValueError(f"{code}: import failed: {type(e).__name__}: {e}") from None
    f = getattr(mod, fn, None)
    if not callable(f):
        raise ValueError(f"{code}: no callable {fn}()")
    if is_async != inspect.iscoroutinefunction(f):
        raise ValueError(f"{code}: {fn}() must be {'async def' if is_async else 'a plain def (not async)'}")
    return Plugin(kind, manifest.id, folder, manifest, module=mod)


def load_method(path: Path) -> MethodCard:
    try:
        meta, body = split_front_matter(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"{path.name}: {e}") from None
    try:
        card = MethodCard.model_validate({**meta, "body": body})
    except ValidationError as e:
        raise ValueError(f"{path.name}: {_fmt(e)}") from None
    if card.id != path.stem:
        raise ValueError(f"{path.name}: id {card.id!r} must equal the file name")
    return card


def _check_feature_dependencies(reg: Registry) -> None:
    """A plugin whose declared `feature:<id>` input is not loaded is rejected (repeat until stable, so a missing
    dependency also rejects the plugins that depend on the rejected one)."""
    changed = True
    while changed:
        changed = False
        for kind, plugins in reg.plugins.items():
            for pid, p in list(plugins.items()):
                missing = [d for d in p.manifest.feature_dependencies() if d not in reg.plugins["feature"]]
                if missing:
                    del plugins[pid]
                    reg.rejected.append(Rejected(p.path, kind, f"depends on feature(s) {missing}, not loaded", pid))
                    changed = True


def load(root: Path | None = None) -> Registry:
    """Discover every plugin under `root` (default plugins/). Never raises for a bad plugin."""
    root = Path(root) if root else PLUGINS_DIR
    reg = Registry()
    if not root.is_dir():
        return reg
    for dirname, kind in KIND_DIRS.items():
        base = root / dirname
        if not base.is_dir():
            continue
        for folder in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
            try:
                plugin = load_plugin(folder, kind)
            except ValueError as e:
                reg.rejected.append(Rejected(folder, kind, str(e), folder.name))
                continue
            if plugin.id in reg.plugins[kind]:
                reg.rejected.append(Rejected(folder, kind, f"duplicate {kind} id {plugin.id!r}", plugin.id))
                continue
            reg.plugins[kind][plugin.id] = plugin
    _check_feature_dependencies(reg)
    mdir = root / "methods"
    if mdir.is_dir():
        for md in sorted(mdir.glob("*.md")):
            try:
                card = load_method(md)
            except ValueError as e:
                reg.rejected.append(Rejected(md, "method", str(e), md.stem))
                continue
            reg.methods[card.id] = card
    return reg


_DEFAULT: Registry | None = None


def default_registry(reload: bool = False) -> Registry:
    """The process-wide registry of plugins/ (loaded once; `reload=True` after an edit)."""
    global _DEFAULT
    if _DEFAULT is None or reload:
        _DEFAULT = load()
    return _DEFAULT
