# Local LLM (LM Studio) — Findings

> Carried over from Funny Oracle (tests run 2026-11-20 with `test_lmstudio.py` and `eval_local_llm.py`). These findings shape Sextant's design: algorithms compute every number, schemas allow `null`, code checks report consistency.

## Setup tested

| | |
|---|---|
| Server | LM Studio, OpenAI-compatible API (`LOCAL_BASE_URL`, another machine on the LAN) |
| GPU | RTX 4050 Notebook, 6 GB VRAM |
| Winner | `prism-ml/bonsai-27b` — 1-bit Qwen3.6-27B, ~3.9 GB, reasoning model |
| LM Studio settings | Thinking ON (the app disables it per request), full GPU offload, context 8K–16K, plugged in / performance mode |

## Results

| Test | gemma-3-1b-it | bonsai-27b (thinking ON) | bonsai-27b (thinking OFF) |
|---|---|---|---|
| Chat | ✅ 1.7 s | ✅ 35.8 s | ✅ 3.5 s (~11 tok/s) |
| JSON AgentReport | ❌ score=72.5 | ✅ 208 s (2,960 tok, mostly thinking) | ✅ 17 s, first try (after prompt fix) |
| Tool call (round 1) | ❌ never calls tools, invents sources | ✅ 12 s | ✅ 3.3 s |
| Summarise tool result | – | ✅ 71 s | ✅ 28 s, cites real numbers |
| Concurrency (3 parallel) | 1.4× | 1.3× | – |

## Intelligence eval (17 auto-graded questions)

| Category | Think OFF | Think ON (partial, 13 Qs) |
|---|---|---|
| compare (3) | 2/3 | 3/3 |
| calc (6) | **2/6** | **6/6** |
| hallucination (2) | 2/2 | 2/2 |
| reasoning (4) | 3/4 | 1/2 so far |
| long context 4K + decoys | ✅ | not run |
| instruction following (4 rules) | ✅ | not run |
| **Total** | **11/17 · ~2 s/question** | **12/13 · avg ~90 s/question** |

**Key findings**
1. Thinking OFF cannot do multi-step arithmetic; thinking ON fixes it at ~40× the time.
2. Retrieval, hallucination resistance, instruction following and long context are fine with thinking off.
3. `report_consistency` failed in both modes (score +0.7 with three bearish key points → "consistent"). Cause: the model wanted `null`, but the schema only allowed `boolean`, so constrained decoding forced `true`.

**Design consequences (adopted in Sextant)**
- Never let the LLM do arithmetic: algorithm plugins compute derived features (SMA distances %, Bollinger %B, ATR %, nearest S/R above/below, P/E, PEG, ATH distance) and agents read finished numbers. This makes thinking-off viable for analysts.
- Schemas must allow every legitimate answer (nullable where the prompt permits `null`); scope "answer null" to missing data only.
- Code-side consistency check: key points carry a direction; Python flags a score whose sign disagrees with the majority → retry or lower confidence.
- Cap thinking: `max_tokens` 4000 with thinking on.

## Per-request thinking control

| Request param | Time | Reasoning | Effect |
|---|---|---|---|
| (none) | 17.7 s | 617 chars | thinking on |
| **`reasoning_effort: "none"`** | **2.3 s** | **0** | **thinking off ✅** |
| `"minimal"` / `"low"` | 16–18 s | 540–627 | still on (model is on/off only) |
| `"off"` | HTTP 400 | – | invalid value |
| `/no_think`, `chat_template_kwargs.enable_thinking`, `reasoning: …` | – | unchanged | ignored |

Keep Thinking ON in LM Studio; send `reasoning_effort: "none"` to turn it off, omit the field to keep it on.

### Thinking policy per step

As implemented in Funny Oracle `OpenAICompatBackend.thinks()` (ported unchanged):

| Step | quick (default) | deep |
|---|---|---|
| Agent tool-selection turns | off | off |
| Agent final report (JSON) | off | on |
| Bull / Bear debate turns | off | on |
| Judge | off | on |

Measured in Funny Oracle: Quick ≈ 6–7 min per swing run, Deep ≈ 20–30 min (estimate). Quick is viable because `get_indicators` returns deterministic labels and pre-computed distances.

## Requirements for the `openai_compat` provider

1. JSON schema enforces structure, not numeric ranges → always validate with Pydantic (`Field(ge=-1, le=1)`).
2. Each schema field gets a `description` with an example ("decimal from -1.0 to 1.0, e.g. 0.35, NOT a percentage"); repeat the rule in the prompt; keep retry-with-feedback.
3. Read `reasoning_content` separately from `content`; strip `<think>…</think>` if it leaks into content.
4. `max_tokens`: ≥ 4000 with thinking, ~1000 without.
5. Final agent turn must be JSON, not free text.
6. `LOCAL_CONCURRENCY=1` (maybe 2).
7. Per-agent timeout for local: 180–300 s.
8. No Google Search grounding → `web_search` + `fetch_url` source plugins; `news_researcher` searches once and shares the brief.
9. Price 0 in `config/models.yaml`; LM Studio returns `usage`, so token logging still works.

## `.env`

```env
LOCAL_BASE_URL=http://<lan-host>:1234/v1
LOCAL_MODEL=prism-ml/bonsai-27b
LOCAL_CONCURRENCY=1
LOCAL_TIMEOUT_S=240
LOCAL_MAX_TURNS=4
LOCAL_THINK_PRESET=quick
LOCAL_MAX_TOKENS_THINK=4000
LOCAL_MAX_TOKENS_FAST=1000
LOCAL_VALIDATION_RETRIES=2
```

## Where local fits

| Use | Verdict |
|---|---|
| Swing, all agents | ✅ |
| Scalp | ❌ too slow — use Gemini |
| Bull / Bear / Judge (no tools) | ✅ |
| Fallback when budget is out | ✅ |
| Overnight batches → bigger evaluation sample | ✅ main benefit |

Caveat: prompts tuned on Bonsai may behave differently on Gemini — results are split per model (different experiment hash).

## Not usable on this GPU
- `openai/gpt-oss-20b` — exceeds 6 GB VRAM.
- Ternary Bonsai 27B (~5.9 GB) — no room for context.
