"""Portable UTF-8 export limited to a single saved run."""
from __future__ import annotations

import io
import json
import re
import zipfile

from api import queries
from core.privacy import redact


def export(run_id: str) -> bytes | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_id):
        return None
    report = queries.run_detail(run_id)
    if report is None:
        return None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as out:
        def put(name, value):
            out.writestr(name, json.dumps(redact(value), ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8"))

        put("manifest.json", {"format": "sextant.research-review", "version": 1, "run_id": run_id,
                              "snapshot_count": len(report["snapshots"])})
        put("report.json", {"export_schema_version": 1, **report})
        for metadata in report["snapshots"]:
            snapshot = queries.snapshot(metadata["id"])
            if snapshot and snapshot["run_id"] == run_id:
                put(f"evidence/snapshot_{metadata['id']}.json", snapshot)
    return buf.getvalue()
