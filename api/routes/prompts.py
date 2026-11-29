"""Prompt versions: list, read, diff; create a new version (never overwrites); activate with explicit confirm."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api import prompts as P

router = APIRouter()


def _call(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/prompts")
def list_prompts():
    return {"prompts": P.list_prompts()}


@router.get("/prompts/{kind}/{name}")
def prompt(kind: str, name: str):
    s = _call(P._summary, kind, name)
    if not s["versions"]:
        raise HTTPException(404, f"{kind} {name} not found")
    return s


@router.get("/prompts/{kind}/{name}/diff")
def diff(kind: str, name: str, a: str, b: str):
    return _call(P.diff, kind, name, a, b)


@router.get("/prompts/{kind}/{name}/{version}")
def read(kind: str, name: str, version: str):
    return _call(P.read, kind, name, version)


class NewVersion(BaseModel):
    body: str
    notes: str = ""
    base: str | None = None


class Activation(BaseModel):
    agents: list[str]
    confirm: bool = False


@router.post("/prompts/{kind}/{name}")
def create_version(kind: str, name: str, req: NewVersion):
    """Save an edit as the next version (vN+1). Existing versions are never changed."""
    return _call(P.create_version, kind, name, req.body, req.notes, req.base)


@router.get("/prompts/{kind}/{name}/{version}/activation")
def activation_plan(kind: str, name: str, version: str, agents: str = ""):
    """Preview: which agent.yaml files would change, and the agent version bump (a new experiment)."""
    return _call(P.activation_plan, kind, name, version, [a for a in agents.split(",") if a])


@router.post("/prompts/{kind}/{name}/{version}/activate")
def activate(kind: str, name: str, version: str, req: Activation):
    """Repoint agents to this version. Requires confirm: true (it starts a new experiment)."""
    try:
        return _call(P.activate, kind, name, version, req.agents, req.confirm)
    except PermissionError as e:
        raise HTTPException(409, str(e))
