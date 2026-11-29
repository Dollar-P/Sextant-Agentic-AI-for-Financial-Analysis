"""Resolve citations against the exact evidence made visible to one agent."""
from __future__ import annotations

import re

MARK = re.compile(r"\bev-[a-zA-Z0-9_-]{4,64}\b")


def ids(value, key=None):
    if isinstance(value, dict):
        return {ref for field, child in value.items() for ref in ids(child, field)}
    if isinstance(value, list):
        return {ref for child in value for ref in ids(child, key)}
    if isinstance(value, str) and key in {"id", "evidence_id", "inputs"} and MARK.fullmatch(value):
        return {value}
    return set()


def audit(report, shared, results):
    allowed = {}
    for domain, block in shared.items():
        for ref in ids(block.get("items", [])):
            allowed[ref] = {"via": "shared", "domain": domain, "snapshot_id": block.get("snapshot")}
    for result in results:
        if result.call.error:
            continue
        for ref in ids(result.envelope):
            allowed[ref] = {"via": "tool", "tool": result.name, "snapshot_id": result.call.snapshot_id}
    cited = set(MARK.findall("\n".join([*report.sources, *report.key_points, report.reasoning])))
    uncited = sum(not (set(MARK.findall(point)) & allowed.keys()) for point in report.key_points)
    return {"resolved": [{"id": ref, **allowed[ref]} for ref in sorted(cited & allowed.keys())],
            "unresolved": sorted(cited - allowed.keys()), "uncited_key_points": uncited,
            "key_points": len(report.key_points), "available_ids": len(allowed)}
