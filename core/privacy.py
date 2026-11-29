"""Redact credential fields from portable or streamed research data."""
from __future__ import annotations

import math
import os
import re

SENSITIVE = re.compile(r"(?:api[_-]?key|secret|authorization|credential|password|access[_-]?token|cookie)", re.I)
QUERY_SECRET = re.compile(r"([?&](?:api[_-]?key|token|access[_-]?token|key|secret|password)=)[^&#\s]+", re.I)
URL_AUTH = re.compile(r"(https?://)[^/\s]+:[^/\s]+@")


def redact(value):
    secrets = tuple(sorted({v for name, v in os.environ.items() if SENSITIVE.search(name) and len(v) >= 8},
                           key=len, reverse=True))

    def clean(item):
        if isinstance(item, dict):
            return {k: clean(v) for k, v in item.items()
                    if not SENSITIVE.search(k)}
        if isinstance(item, list):
            return [clean(v) for v in item]
        if isinstance(item, str):
            item = URL_AUTH.sub(r"\1", item)
            item = QUERY_SECRET.sub(r"\1[redacted]", item)
            for secret in secrets:
                item = item.replace(secret, "[redacted]")
            return item
        if isinstance(item, float) and not math.isfinite(item):
            return None
        return item

    return clean(value)
