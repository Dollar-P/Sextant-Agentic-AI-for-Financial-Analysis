"""Prompt versions (ARCHITECTURE §4.5): templates prompts/templates/<name>/vN.md and agent focus files
plugins/agents/<agent>/focus/vN.md.

Read side: list, read, diff, and which agents use each version. Every existing version is immutable through the API.
Paths are resolved at call time from core.agents.PROMPTS_DIR and core.registry.PLUGINS_DIR.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

import core.agents as agents_mod
import core.registry as registry_mod
from core.registry import split_front_matter

KINDS = ("template", "focus")
VERSION = re.compile(r"^v(\d+)$")
# bull_reply has no agent of its own: the debate stage uses bull_reply@<bull's template version>
FOLLOWS = {"bull_reply": "bull"}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def _dir(kind: str, name: str) -> Path:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise ValueError(f"invalid prompt name {name!r}")
    if kind == "template":
        return agents_mod.PROMPTS_DIR / name
    return registry_mod.PLUGINS_DIR / "agents" / name / "focus"


def versions(kind: str, name: str) -> list[str]:
    d = _dir(kind, name)
    if not d.is_dir():
        return []
    vs = [p.stem for p in d.glob("v*.md") if VERSION.match(p.stem)]
    return sorted(vs, key=lambda v: int(v[1:]))


def _agent_manifests() -> dict[str, dict]:
    """agent id → {template, focus, version, path} straight from agent.yaml (also disabled / rejected agents)."""
    import yaml

    out = {}
    for f in sorted((registry_mod.PLUGINS_DIR / "agents").glob("*/agent.yaml")):
        try:
            m = yaml.safe_load(_read(f)) or {}
        except Exception:
            continue
        out[m.get("id") or f.parent.name] = {"template": m.get("template"), "focus": m.get("focus"),
                                             "version": m.get("version"), "path": f}
    return out


def users(kind: str, name: str) -> dict[str, list[str]]:
    """version → agents whose agent.yaml currently points at it."""
    out: dict[str, list[str]] = {}
    for aid, m in _agent_manifests().items():
        if kind == "template" and m["template"]:
            tname, tver = m["template"].split("@", 1)
            if tname == name or FOLLOWS.get(name) == tname:
                out.setdefault(tver, []).append(aid if tname == name else f"{aid} (via {tname})")
        elif kind == "focus" and aid == name and m["focus"]:
            out.setdefault(m["focus"], []).append(aid)
    return out


def list_prompts() -> list[dict]:
    items = []
    tdir = agents_mod.PROMPTS_DIR
    for d in sorted(p for p in tdir.iterdir() if p.is_dir()) if tdir.is_dir() else []:
        items.append(_summary("template", d.name))
    for aid in sorted(_agent_manifests()):
        if versions("focus", aid):
            items.append(_summary("focus", aid))
    return items


def _summary(kind: str, name: str) -> dict:
    vs, us = versions(kind, name), users(kind, name)
    return {"kind": kind, "name": name, "versions": vs, "latest": vs[-1] if vs else None,
            "active": sorted(us), "used_by": us, "follows": FOLLOWS.get(name) if kind == "template" else None}


def read(kind: str, name: str, version: str) -> dict:
    if not VERSION.match(version):
        raise ValueError(f"invalid version {version!r}")
    p = _dir(kind, name) / f"{version}.md"
    if not p.is_file():
        raise FileNotFoundError(f"{kind} {name}@{version} not found")
    text = _read(p)
    meta, body = split_front_matter(text)
    return {"kind": kind, "name": name, "version": version, "meta": meta, "body": body, "text": text,
            "used_by": users(kind, name).get(version, []), "path": p.relative_to(registry_mod.ROOT).as_posix()
            if p.is_relative_to(registry_mod.ROOT) else str(p), "immutable": True}


def diff(kind: str, name: str, a: str, b: str) -> dict:
    ta, tb = read(kind, name, a)["body"], read(kind, name, b)["body"]
    lines = list(difflib.unified_diff(ta.splitlines(), tb.splitlines(), f"{name}@{a}", f"{name}@{b}", lineterm=""))
    return {"kind": kind, "name": name, "a": a, "b": b, "diff": "\n".join(lines), "changed": bool(lines)}


# --- write side: a new version (never overwrites) and an explicit, confirmed repoint of agents -----------------

VAR = re.compile(r"(?<!\{)\{([a-z_][a-z0-9_]*)\}(?!\})")


def _variables(body: str) -> list[str]:
    return sorted(set(VAR.findall(body)))


def create_version(kind: str, name: str, body: str, notes: str = "", base: str | None = None) -> dict:
    """Write <dir>/v<N+1>.md with front matter (id, created, notes, based_on, variables). Never overwrites: the
    file is opened with mode "x". Not used by any agent until activated."""
    from datetime import datetime, timezone

    from core.registry import focus_sections

    vs = versions(kind, name)
    if not vs:
        raise FileNotFoundError(f"{kind} {name} not found")
    base = base or vs[-1]
    prev = read(kind, name, base)
    body = body.replace("\r\n", "\n").strip("\n") + "\n"
    if body.lstrip().startswith("---"):
        raise ValueError("send the body only; front matter is written by the server")
    if not body.strip():
        raise ValueError("empty prompt")
    if body.strip() == prev["body"].strip():
        raise ValueError(f"no change from {name}@{base}")
    if kind == "focus":
        missing = sorted(set(focus_sections(prev["text"])) - set(focus_sections("---\n{}\n---\n" + body)))
        if missing:
            raise ValueError(f"focus sections missing: {missing} (keep ## stock / ## crypto / ## gold)")
        variables: list[str] = []
    else:
        variables = _variables(body)
        allowed = set(prev["meta"].get("variables") or []) | set(_variables(prev["body"]))
        unknown = sorted(set(variables) - allowed)
        if unknown:
            raise ValueError(f"unknown template variables {unknown}; allowed: {sorted(allowed)}")
    new = f"v{int(vs[-1][1:]) + 1}"
    pid = f"{name}@{new}" if kind == "template" else f"{name}/focus@{new}"
    note = " ".join((notes or "edited in the UI").split())
    text = (f"---\nid: {pid}\ncreated: {datetime.now(timezone.utc).date().isoformat()}\nnotes: {note}\n"
            f"based_on: {base}\nvariables: [{', '.join(variables)}]\n---\n{body}")
    path = _dir(kind, name) / f"{new}.md"
    with open(path, "x", encoding="utf-8", newline="\n") as f:     # "x": fails if the file exists
        f.write(text)
    return read(kind, name, new)


def _bump(version: str) -> str:
    parts = [int(x) for x in str(version).split(".")]
    while len(parts) < 3:
        parts.append(0)
    return f"{parts[0]}.{parts[1] + 1}.0"


def activation_plan(kind: str, name: str, version: str, agents: list[str]) -> dict:
    """What activating <name>@<version> for `agents` would change (read-only preview)."""
    read(kind, name, version)                                          # exists?
    if kind == "template" and name in FOLLOWS:
        raise ValueError(f"{name} has no agent of its own: it follows the {FOLLOWS[name]} template version "
                         f"({FOLLOWS[name]}@vN uses {name}@vN); create and activate {FOLLOWS[name]}@{version}")
    mans = _agent_manifests()
    if not agents:
        raise ValueError("choose at least one agent")
    changes = []
    for aid in agents:
        m = mans.get(aid)
        if m is None:
            raise ValueError(f"unknown agent {aid!r}")
        if kind == "template":
            if not m["template"] or m["template"].split("@", 1)[0] != name:
                raise ValueError(f"agent {aid} does not use template {name}")
            field, cur, new = "template", m["template"], f"{name}@{version}"
        else:
            if aid != name:
                raise ValueError(f"focus {name} belongs to agent {name}, not {aid}")
            field, cur, new = "focus", m["focus"], version
        if cur == new:
            raise ValueError(f"agent {aid} already uses {new}")
        changes.append({"agent": aid, "file": m["path"].relative_to(registry_mod.ROOT).as_posix()
                        if m["path"].is_relative_to(registry_mod.ROOT) else str(m["path"]),
                        "field": field, "from": cur, "to": new,
                        "version_from": str(m["version"]), "version_to": _bump(m["version"])})
    return {"kind": kind, "name": name, "version": version, "changes": changes,
            "new_experiment": True,
            "message": "This changes the agent prompt and version: the next run starts a new experiment."}


def _set_field(text: str, field: str, value: str) -> str:
    pat = re.compile(rf"^({field}:[ \t]*)(\S+)", re.M)
    if not pat.search(text):
        raise ValueError(f"no {field}: line")
    return pat.sub(lambda m: m.group(1) + value, text, count=1)


def activate(kind: str, name: str, version: str, agents: list[str], confirm: bool) -> dict:
    """Point agents at <name>@<version> and bump each agent's version (a new experiment). Needs confirm=True.
    Edits only the `template:`/`focus:` and `version:` lines (comments kept). Rolls back if an agent stops loading."""
    if confirm is not True:
        raise PermissionError("activation starts a new experiment and needs confirm: true")
    plan = activation_plan(kind, name, version, agents)
    mans = _agent_manifests()
    originals: dict[Path, str] = {}
    try:
        for c in plan["changes"]:
            p = mans[c["agent"]]["path"]
            raw = p.read_bytes().decode("utf-8")
            originals[p] = raw
            new = _set_field(_set_field(raw, c["field"], c["to"]), "version", c["version_to"])
            p.write_bytes(new.encode("utf-8"))
        reg = registry_mod.default_registry(reload=True)
        bad = [r.reason for r in reg.rejected if r.kind == "agent" and r.id in agents]
        if bad or any(reg.get("agent", a) is None for a in agents):
            raise ValueError(f"agent no longer loads after the change: {bad}")
    except Exception:
        for p, raw in originals.items():
            p.write_bytes(raw.encode("utf-8"))
        registry_mod.default_registry(reload=True)
        raise
    return {**plan, "applied": True}
