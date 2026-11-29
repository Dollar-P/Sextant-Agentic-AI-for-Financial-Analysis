from datetime import datetime, timedelta, timezone

from core.citations import audit
from core.contracts import AgentReport, ToolCall
from core.data.sec import select_facts
from core.data.news import clean_text
from core.tools import ToolResult


def test_ifrs_non_usd_filings_and_historical_leakage():
    accepted = datetime(2026, 4, 9, 10, 21, tzinfo=timezone.utc)
    idx = {"a": {"form": "20-F", "accepted": accepted},
           "b": {"form": "6-K", "accepted": accepted + timedelta(days=90)}}
    document = {"facts": {"ifrs-full": {
        "Revenue": {"units": {"ARS": [
            {"accn": "a", "form": "20-F", "start": "2025-01-01", "end": "2025-12-31", "val": 1230},
            {"accn": "b", "form": "6-K", "start": "2026-01-01", "end": "2026-03-31", "val": 456},
        ]}}
    }}}
    rows = list(select_facts(1469395, document, idx, accepted, accepted))
    assert [(r.unit, r.value["duration"], r.value["taxonomy"], r.reference) for r in rows] == [
        ("ARS", "annual", "ifrs-full", "a")]
    assert len(list(select_facts(1469395, document, idx, accepted, None))) == 2


def test_citations_scope_evidence_to_agent():
    shared = {"macro": {"snapshot": 7, "items": [{"id": "ev-shared"}]}}
    result = ToolResult("get_macro_series", {}, {"evidence_id": "ev-called"},
                        ToolCall(tool="get_macro_series", snapshot_id=9))
    report = AgentReport(agent="macro", key_points=["Observation [ev-shared]", "Inference [ev-madeup]"],
                         reasoning="Independent source [ev-called]", sources=["ev-other_agent"])
    citations = audit(report, shared, [result])
    assert {item["snapshot_id"] for item in citations["resolved"]} == {7, 9}
    assert citations["unresolved"] == ["ev-madeup", "ev-other_agent"]
    assert citations["uncited_key_points"] == 1


def test_news_repair_preserves_valid_utf8():
    name = "Pampa Energía"
    assert clean_text(name, 90) == clean_text(name.encode("utf-8").decode("latin-1"), 90) == name


def test_gemini_schema_path_receives_enriched_tool_and_returns_its_citation(fresh_db):
    import asyncio
    import json

    from core.agents import AgentContext, Analyst
    from core.context import AgentExecutor
    from core.events import NULL_SINK
    from core.llm.gateway import LLM
    from core.registry import default_registry
    from core.tools import ToolSpec
    from tests.fakes import AGENT, FakeGemini, fn_call_response, text_response

    class EvidenceTool:
        results = []

        async def list_tools(self):
            schema = {"type": "object", "properties": {"ticker": {"type": "string"}}, "required": ["ticker"]}
            return [ToolSpec("get_financial_statements", "Reported filings", schema)]

        async def call(self, name, args):
            assert name == "get_financial_statements" and args == {"ticker": "PAM"}
            return {"data": {"revenue": 1998000000}, "evidence_id": "ev-reported"}, ToolCall(tool=name, snapshot_id=5)

    def answer(request):
        responses = [part.function_response for content in request["contents"] for part in content.parts
                     if part.function_response]
        assert responses and "ev-reported" in str(responses[0].response)
        return text_response(json.dumps({**AGENT, "key_points": ["Revenue was USD 1.998b [ev-reported]"],
                                         "sources": ["ev-reported"]}))

    client = FakeGemini([fn_call_response(("get_financial_statements", {"ticker": "PAM"})), answer])
    agent = Analyst(default_registry().get("agent", "business"), LLM("gemini", client=client), "gemini-3.5-flash-lite",
                    AgentExecutor(EvidenceTool(), "business", NULL_SINK))
    context = AgentContext("PAM", "stock", "swing", "1W", "1d", research=True,
                           shared_evidence={"fundamental": {"snapshot": 7, "items": [{"id": "ev-shared"}]}})
    report = asyncio.run(agent.run(context))
    tool = client.requests[0]["config"].tools[0].function_declarations[0]
    assert tool.name == "get_financial_statements"
    assert "ev-shared" in client.requests[0]["contents"][0].parts[0].text
    assert report.citations["resolved"][0]["snapshot_id"] == 5
    assert report.citations["uncited_key_points"] == 0
