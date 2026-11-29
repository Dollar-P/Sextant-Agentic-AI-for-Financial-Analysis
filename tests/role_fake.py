"""Role-aware fake Gemini client: answers by inspecting the system prompt, so parallel agents get the right reply.
Ported from Funny Oracle tests/test_orchestrator.py (RoleFake + synthetic_prices) with the v2 output fields
(Funny Oracle tests/pro/fakes_pro.py)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from google.genai import errors

from tests.fakes import V2_FIELDS, VERDICT, fn_call_response, text_response

SCORES = {"business": 0.5, "technical": -0.4, "valuation": 0.2, "macro": 0.1, "psychology": 0.6}


class RoleFake:
    def __init__(self, fail_agents=(), judge_adj=0.15, search_ok=True):
        self.fail_agents = set(fail_agents)
        self.judge_adj = judge_adj
        self.search_ok = search_ok
        self.requests = []
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._gen))

    async def _gen(self, model, contents, config):
        self.requests.append((model, contents, config))
        sys_ = (config.system_instruction or "") if config else ""
        if isinstance(contents, str):  # capability probe
            if not self.search_ok:
                raise errors.APIError(400, {"error": {"message": "unsupported", "status": "INVALID_ARGUMENT"}})
            return text_response("OK", prompt=5, out=1, thoughts=0)
        if "JUDGE" in sys_:
            return text_response(json.dumps({**VERDICT, "adjustment": self.judge_adj,
                                             "headline": "Bulls win by a whisker"}))
        if "You are the BULL giving the final" in sys_:
            return text_response(json.dumps({"argument": "BULL reply " + "word " * 120,
                                             "strongest_opponent_point": "bear point"}))
        if "You are the BULL, opening" in sys_:
            return text_response(json.dumps({"argument": "BULL opening case",
                                             "strongest_opponent_point": "likely bear point"}))
        if "You are the BEAR" in sys_:
            return text_response(json.dumps({"argument": "BEAR rebuttal case",
                                             "strongest_opponent_point": "bull opening point"}))
        if "news researcher" in sys_:
            return text_response(json.dumps({"bullets": ["News A"], "links": []}))
        role = next(a for a in SCORES if f"senior {a}" in sys_ or
                    (a == "business" and "business / fundamental" in sys_) or
                    (a == "psychology" and "market psychology" in sys_))
        if role in self.fail_agents:
            return text_response("garbage")
        has_fn_response = any(p.function_response for c in contents for p in (c.parts or []))
        if not has_fn_response:
            tool = config.tools[0].function_declarations[0].name
            return fn_call_response((tool, {"ticker": "NVDA"}))
        return text_response(json.dumps({"score": SCORES[role], "confidence": 0.8, "key_points": ["a", "b", "c"],
                                          "reasoning": "r", "sources": [], **V2_FIELDS}))


@pytest.fixture()
def synthetic_prices(monkeypatch):
    def fake_fetch(ticker, interval="1d", period=None):
        rng = np.random.default_rng(0)
        n = 260
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
        idx = pd.date_range(end=datetime.now(timezone.utc), periods=n, freq="D")
        return pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1}, index=idx)

    monkeypatch.setattr("core.data.fetch_ohlcv", fake_fetch)
