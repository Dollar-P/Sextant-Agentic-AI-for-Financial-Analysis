"""Template stage: async run(ctx, params). Read/write declared RunContext slots, emit events via ctx (P3)."""
from __future__ import annotations

from typing import Any


async def run(ctx: Any, params: dict[str, Any]) -> None:
    ctx.slots.setdefault("notes", []).append(params["message"])
