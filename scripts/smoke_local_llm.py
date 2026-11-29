"""One small gateway smoke test against the local OpenAI-compatible server (LM Studio). Free, no tools.

    python scripts/smoke_local_llm.py

Loads .env (LOCAL_BASE_URL, LOCAL_MODEL) without printing it; the host is never printed. Sends one DebateOutput
request through core.llm (thinking off, preset quick). Records provenance:
- the model id the server reports, in the result and in llm_usage (run_id smoke-<time>, provider openai_compat);
- a JSON record in data/smoke_local_llm.json (git-ignored).
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from core.contracts import DebateOutput  # noqa: E402
from core.llm import LLM  # noqa: E402
from core.llm import settings as S  # noqa: E402
from core.store import connect  # noqa: E402


async def main() -> int:
    run_id = "smoke-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    requested = S.LOCAL_PREFIX + S.local("LOCAL_MODEL")
    llm = LLM("openai_compat", run_id=run_id, think_preset="quick")
    t0 = time.perf_counter()
    res = await llm.run_agent(agent="smoke", system="You are the BULL in a one-line test.",
                              user="Reply with argument 'ok' and strongest_opponent_point 'none'.",
                              schema=DebateOutput, model=requested, max_turns=1)
    elapsed = time.perf_counter() - t0
    with connect() as conn:
        row = conn.execute("SELECT provider, model, input_tokens, output_tokens, cost_usd FROM llm_usage"
                           " WHERE run_id = ?", (run_id,)).fetchone()
    record = {"run_id": run_id, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "requested_model": requested, "served_model": res.model, "ok": res.error is None,
              "error": res.error, "elapsed_s": round(elapsed, 2), "output": res.output.model_dump() if res.output else None,
              "llm_usage": dict(row) if row else None, "base_url": "(LOCAL_BASE_URL from .env, not recorded)"}
    out = ROOT / "data" / "smoke_local_llm.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in record.items() if k != "base_url"}, indent=1))
    return 0 if res.error is None else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
