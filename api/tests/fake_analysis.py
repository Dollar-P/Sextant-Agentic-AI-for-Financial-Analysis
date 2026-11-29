"""Offline test adapter and Chrome fixture app. This module is not an execution profile."""
import asyncio
import os

from api import analysis_jobs as jobs
from api.analysis import Analysis
from api.main import ReadOnlyGets, create_app
from core.llm.gateway import AgentResult, LLM
from core.llm.mock import MockBackend


class DisplayBackend(MockBackend):
    async def run(self, **kwargs):
        self.llm.before_call()
        await asyncio.sleep(float(os.environ.get("SEXTANT_TEST_ANALYSIS_DELAY", "0.03")))
        job = jobs.get(self.llm.run_id)
        if job["think_preset"] == "deep" and kwargs["agent"] == "valuation":
            self.llm.after_call(True)
            return AgentResult(output=None, error="Fixture valuation response failed.")
        result = await super().run(**kwargs)
        self.llm.after_call(True)
        if result.output and kwargs["agent"] == "business":
            result.output.reasoning = ("This fixture uses a recorded company profile and price window. "
                                       "The business case depends on sustained demand and margins.")
            result.output.key_points = ["Recorded fundamentals establish a profitability reference.",
                                        "The price history shows a wide range of recent outcomes.",
                                        "A change in company guidance would weaken the case."]
        return result


def fake_llm(provider, **kwargs):
    llm = LLM(provider, **kwargs)
    llm.backend = DisplayBackend(llm)
    return llm


app = ReadOnlyGets(create_app(Analysis(local_launcher=True, fake_llm=fake_llm)))


def seed_interrupted():
    """Plant a job as a crash would leave it. The fixture server reconciles it on startup."""
    from uuid import uuid4

    from api.analysis_profiles import Selection, resolve
    from core.execution_lock import execution_owner

    with execution_owner():
        jobs.migrate()
        launch = resolve(Selection(ticker="NVDA", mode="swing", horizon="1W", profile_id="gemini-swing",
                                   purpose="smoke"), True, True)
        run_id, _ = jobs.admission(launch, uuid4().hex, uuid4().hex, uuid4().hex)
        jobs.start(run_id)
        jobs.stage(run_id, "analysts")
        jobs.begin_call(run_id, paid=True)


if __name__ == "__main__":
    seed_interrupted()
