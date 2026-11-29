"""Numbers cited by a report must appear in the run's tool results or injected features (new check).

A cited number matches a known number if it equals it at the cited precision (e.g. "27.9" for 27.93, "91,250" for
91250.4) or within `rel_tol`. Ignored: numbers attached to letters (SMA50, RSI14, 1M), years 1900–2100, small
integers below `ignore_below`, and the score / confidence the report itself states."""
from __future__ import annotations

import re

from core.contracts import AlgoInputs, AlgoOutput

NUM = re.compile(r"(?<![A-Za-z0-9_.])[-+−]?\d[\d,]*(?:\.\d+)?(?![A-Za-z0-9_])")


def _parse(tok: str) -> tuple[float, int] | None:
    t = tok.replace(",", "").replace("−", "-").lstrip("+")
    try:
        v = float(t)
    except ValueError:
        return None
    decimals = len(t.split(".")[1]) if "." in t else 0
    return v, decimals


def known_numbers(texts: list[str]) -> list[float]:
    out = []
    for t in texts:
        for tok in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", t):
            try:
                out.append(float(tok))
            except ValueError:
                continue
    return out


def verified(v: float, decimals: int, known: list[float], rel_tol: float) -> bool:
    half = 0.5 * 10 ** -decimals
    for k in known:
        for kk in (k, -k):
            if abs(v - kk) <= half + 1e-12 or (kk and abs(v - kk) <= rel_tol * abs(kk)):
                return True
    return False


def unverified(text: str, known: list[float], rel_tol: float, ignore_below: float) -> list[str]:
    bad = []
    for tok in NUM.findall(text):
        p = _parse(tok)
        if p is None:
            continue
        v, dec = p
        if dec == 0 and (abs(v) < ignore_below or 1900 <= v <= 2100):
            continue
        if not verified(v, dec, known, rel_tol):
            bad.append(tok)
    return bad


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    known = known_numbers(inputs.context.get("tool_texts") or [])
    found: list[str] = []
    for r in inputs.reports:
        if not r.ok:
            continue
        found += unverified(" ".join([*r.key_points, r.reasoning]), known + [r.score, r.confidence],
                            params["rel_tol"], params["ignore_below"])
    return AlgoOutput(flags=["unverified_numbers"] if found else [], values={"unverified": found[:20]})
