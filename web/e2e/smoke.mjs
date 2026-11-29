// Chrome smoke and review screenshots against scripts/ui_smoke.py's offline copy.
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright-core";
import { v2Checks } from "./workspace.mjs";

const [base = "http://127.0.0.1:8000", mode = "seeded", screenshots] = process.argv.slice(2);
const results = [], errors = [], external = [];
const expectedConsole = new Set();
const api = async (path) => {
  const response = await fetch(base + "/api" + path);
  if (!response.ok) throw new Error(path + ": " + response.status);
  return response.json();
};

function check(name, ok, info = "") {
  results.push({ name, ok: !!ok, ...(info ? { info } : {}) });
}

const executablePath = process.env.SEXTANT_SMOKE_BROWSER;
const browser = await chromium.launch({ ...(executablePath ? { executablePath } : { channel: "chrome" }), headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1120 },
  colorScheme: process.env.SEXTANT_SMOKE_THEME === "dark" ? "dark" : "light", timezoneId: "UTC" });
if (mode !== "v2") await page.addInitScript(() => localStorage.setItem("sextant:interface", '"research"'));
await page.route("**/*", (route) => {
  if (new URL(route.request().url()).origin === base) return route.continue();
  external.push(route.request().url());
  return route.abort();
});
page.on("pageerror", (err) => errors.push(err.stack ?? String(err)));
page.on("console", (message) => {
  if (message.type() === "error" && !expectedConsole.has(message.location().url)) errors.push(message.text());
});
page.setDefaultTimeout(30000);
if (screenshots) await mkdir(screenshots, { recursive: true });

async function capture(name, section) {
  if (!screenshots) return;
  if (section) {
    const target = page.locator(section);
    await target.evaluate((el) => window.scrollBy(0, el.getBoundingClientRect().top - 22));
  } else {
    await page.evaluate(() => window.scrollTo(0, 0));
  }
  await page.screenshot({ path: join(screenshots, name + ".png"), animations: "disabled" });
}

async function captureLab(name) {
  await capture("r4-desktop-" + name);
  await page.setViewportSize({ width: 390, height: 900 });
  await capture("r4-narrow-" + name);
  check(name + " fits the narrow viewport", await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.setViewportSize({ width: 1440, height: 1120 });
}

async function labViews() {
  await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Research Lab", exact: true }).click();
  await page.getByRole("region", { name: "Saved research reports" }).waitFor();
  await page.getByLabel("Filter by ticker").fill("NVDA");
  await page.locator('select[name="sample"]').selectOption("headline");
  await page.getByRole("button", { name: "Apply" }).click();
  await page.waitForURL("**headline_only=true*");
  await page.waitForFunction(() => document.querySelectorAll(".history-table tbody tr").length === 1);
  await page.locator(".history-table tbody").getByText("Headline eligible").waitFor();
  check("Lab applies ticker and eligibility before returning history",
    await page.locator(".history-table tbody tr").count() === 1 && await page.getByText("NVDA report", { exact: true }).isVisible());
  await captureLab("history");
  await page.getByRole("link", { name: "Experiments", exact: true }).click();
  await page.getByRole("region", { name: "Saved experiments" }).waitFor();
  await page.locator("input[name=a]").first().check();
  await page.locator("input[name=b]").last().check();
  await page.getByRole("heading", { name: /Differences/ }).waitFor();
  await captureLab("experiment-comparison");
  await page.getByRole("navigation", { name: "Research Lab views" }).getByRole("link", { name: "Evaluation", exact: true }).click();
  await page.getByRole("heading", { name: "Exploratory forecast performance" }).waitFor();
  const exp = (await api("/experiments")).experiments.find((e) => e.note === "Illustrative evaluation sample");
  await page.getByLabel("Experiment").selectOption(String(exp.id));
  await page.getByRole("region", { name: "Forecast metrics" }).waitFor();
  check("scoped evaluation shows sample sizes and paired baseline differences",
    await page.getByRole("region", { name: "Baseline differences" }).isVisible() &&
    await page.getByText("No smoke runs in this scope.").isVisible() &&
    (await api("/evaluation?experiment=" + exp.id)).report.n_evaluated_runs === 1);
  await captureLab("evaluation");
  await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Plugins", exact: true }).click();
  await page.getByLabel("Find a plugin").fill("macro");
  await page.getByRole("region", { name: "Plugin details" }).getByRole("heading", { name: "US macro snapshot" }).waitFor();
  await page.getByText("Related plugins and pipelines").waitFor();
  check("Tools shows versions, dependencies and read-only links",
    await page.getByText("get_macro · Version 1.1.0", { exact: true }).isVisible());
  await captureLab("plugin-inventory");
  await page.getByRole("link", { name: "Pipelines", exact: true }).click();
  await page.getByRole("heading", { name: "Compute forecast and baselines" }).waitFor();
  await captureLab("pipelines");
  await page.getByRole("link", { name: "Models and costs", exact: true }).click();
  await page.getByRole("region", { name: "Model pricing and history" }).waitFor();
  await captureLab("models-and-costs");
}

async function openReport(id) {
  await page.goto(base + "/run/" + id);
  await page.getByRole("heading", { name: /Research report$/ }).waitFor();
}

async function startRun() {
  await page.goto(base + "/runs");
  await page.locator("summary").filter({ hasText: "Mock analysis" }).click();
  await page.getByRole("button", { name: "Start mock run" }).click();
  await page.waitForURL(/\/run\/[0-9a-f]{32}$/);
  await page.getByRole("heading", { name: /Research report$/ }).waitFor();
  return page.url().split("/run/")[1];
}

const detailRoute = /\/api\/runs\/[a-f0-9]{32}$/;
const streamRoute = /\/api\/runs\/[a-f0-9]{32}\/events(?:\?|$)/;

async function runWithInterruptedProgress() {
  let discardedSaved = false;
  let droppedStream = false;
  const resumeAttempts = [];
  const dropOnce = async (route) => {
    if (droppedStream) {
      resumeAttempts.push(new URL(route.request().url()).searchParams.get("after"));
      return route.continue();
    }
    droppedStream = true;
    const run = route.request().url().split("/").at(-2);
    const sample = JSON.stringify({ run_id: run, seq: 1, type: "run_started", ts: 0 });
    return route.fulfill({ contentType: "text/event-stream", body: "retry: 75\nid: 1\nevent: run_started\ndata: " + sample + "\n\n" });
  };
  const delaySavedOnce = async (route) => {
    const real = await route.fetch();
    const detail = await real.json();
    if (!discardedSaved && detail.run && detail.live) {
      discardedSaved = true;
      return route.fulfill({ response: real, json: { live: detail.live } });
    }
    return route.fulfill({ response: real });
  };
  await page.route(streamRoute, dropOnce);
  await page.route(detailRoute, delaySavedOnce);
  try {
    const id = await startRun();
    check("SSE reconnect resumes with the last event sequence", droppedStream && resumeAttempts.includes("1"), resumeAttempts.join(", "));
    check("saved report wins after a stale terminal detail response", discardedSaved && (await api("/runs/" + id)).run.run_id === id);
    return id;
  } finally {
    await page.unroute(streamRoute, dropOnce);
    await page.unroute(detailRoute, delaySavedOnce);
  }
}

async function fresh() {
  await page.goto(base + "/runs");
  await page.getByRole("heading", { name: "No saved reports" }).waitFor();
  await page.locator("summary").filter({ hasText: "Mock analysis" }).click();
  check("fresh History shows an empty state and the mock form", await page.getByRole("button", { name: "Start mock run" }).isVisible());
  await page.getByRole("navigation", { name: "Research Lab views" }).getByRole("link", { name: "Evaluation", exact: true }).click();
  await page.getByText("No evaluated headline runs yet.").waitFor();
  check("fresh Evaluation shows an empty state", (await api("/evaluation")).report.n_evaluated_runs === 0);
  const budget = await api("/budget"), models = await api("/models");
  check("fresh budget and model estimates are available", budget.tracked_usd === 0 && models.models.length > 0);
  await page.goto(base + "/");
  await page.getByRole("heading", { name: "No reports yet" }).waitFor();
  check("fresh Home offers a guided demo and an empty watchlist",
    await page.getByRole("heading", { name: "Follow an asset" }).isVisible() &&
    await page.getByRole("link", { name: "Start an analysis" }).first().isVisible());
  await assetWorkspace(false);
}

async function assetWorkspace(withResearch) {
  let writes = 0;
  const count = (request) => { if (request.url().includes("/api/") && request.method() !== "GET") writes += 1; };
  page.on("request", count);
  const assetNav = page.getByRole("navigation", { name: "Asset views" });
  const views = [
    ["Overview", "01-overview", "Latest close"],
    ["Technicals", "02-technicals", "Relative strength index"],
    ["Fundamentals", "03-fundamentals", "Gross margin"],
    ["Macro", "04-macro", "Federal funds rate"],
    ["News", "05-news", "News and event timeline"],
  ];
  async function showAssetView([view, image, marker], width = "desktop") {
    await assetNav.getByRole("link", { name: view, exact: true }).click();
    await page.getByText(marker, { exact: view !== "News" }).first().waitFor();
    if (view === "News") await page.locator(".current-news li").first().waitFor();
    if (withResearch) await capture(width + "-" + image);
    return page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
  }
  await page.goto(base + "/explore");
  await page.getByRole("heading", { name: "Explore", exact: true }).waitFor();
  if (withResearch && screenshots) {
    await page.getByRole("heading", { name: "Browse assets" }).waitFor();
    await capture("desktop-00-discovery");
    await page.setViewportSize({ width: 390, height: 900 });
    await capture("narrow-00-discovery");
    await page.setViewportSize({ width: 1440, height: 1120 });
  }
  await page.getByLabel("Find an asset").fill("NVIDIA");
  await page.getByRole("link", { name: /NVDA NVIDIA/ }).click();
  await page.getByRole("heading", { name: "NVDA NVIDIA" }).waitFor();
  const chart = page.getByRole("img", { name: "Adjustable candlestick and volume chart" });
  await chart.waitFor();
  const fixtureLabel = page.getByText("Current market data · Recorded fixture data", { exact: true });
  await fixtureLabel.waitFor();
  check("Research opens a ticker from curated discovery and labels recorded data", page.url().endsWith("/asset/NVDA") &&
    await fixtureLabel.isVisible());
  const priceRange = page.getByRole("group", { name: "Price range" });
  const firstLength = await chart.locator("g.candle-up, g.candle-down").count();
  const history = page.waitForResponse((response) => response.url().includes("/api/history/NVDA") && response.url().includes("period=1mo"));
  await priceRange.getByRole("button", { name: "1M", exact: true }).click();
  const changed = await (await history).json();
  await page.getByText(new RegExp("^" + changed.candles.length + " bars")).waitFor();
  check("range control requests and draws a different number of candles with volume", changed.candles.length < firstLength &&
    await chart.locator("g.candle-up, g.candle-down").count() === changed.candles.length && await chart.locator(".volume-bar").count() > 0);
  const bar = page.getByRole("slider", { name: "Inspect bar" });
  const position = Number(await bar.inputValue());
  await bar.press("ArrowLeft");
  check("keyboard chart inspection changes the displayed bar", Number(await bar.inputValue()) === position - 1);
  const saved = page.getByRole("region", { name: "Saved research" });
  if (withResearch) {
    await saved.getByRole("link", { name: "Open saved report" }).waitFor();
    check("asset offers a saved report and ticker-filtered history", (await saved.getByRole("link", { name: "All NVDA research" }).getAttribute("href")) === "/runs?ticker=NVDA");
  } else {
    await saved.getByText("No saved research for NVDA.").waitFor();
    check("fresh asset exploration works without a saved report", (await api("/runs?ticker=NVDA")).runs.length === 0);
  }
  for (const view of views) await showAssetView(view);
  check("all current-data views render from fixtures", true);
  await assetNav.getByRole("link", { name: "Technicals", exact: true }).click();
  const overlays = page.getByLabel("Indicator overlay");
  await overlays.waitFor();
  const requests = [];
  const trackOverlay = (request) => { if (request.url().includes("/workspace/technical")) requests.push(request.url()); };
  page.on("request", trackOverlay);
  await overlays.selectOption("Bollinger");
  check("indicator overlays use loaded bars without another workspace request", requests.length === 0 &&
    await page.locator(".indicator-overlay").count() === 3);
  page.off("request", trackOverlay);
  await assetNav.getByRole("link", { name: "Macro", exact: true }).click();
  await page.getByText("FRED has no observation for the comparison month", { exact: false }).first().waitFor();
  check("Macro exposes missing CPI and separates percentage points from percent",
    await page.getByText(/1-month change .* pp/).first().isVisible() && await page.getByText(/1-month change .*%/).first().isVisible());
  await assetNav.getByRole("link", { name: "News", exact: true }).click();
  await page.getByRole("heading", { name: "Issuer coverage" }).waitFor();
  check("News distinguishes issuer headlines from market context",
    await page.getByRole("heading", { name: "Market context" }).isVisible());
  await assetNav.getByRole("link", { name: "Fundamentals", exact: true }).click();
  await page.getByText("74.92%", { exact: true }).waitFor();
  check("fundamentals show normalized units and unknown observation dates", await page.getByText("Observation time unavailable", { exact: false }).first().isVisible());
  await page.goto(base + "/asset/BTC?view=fundamentals");
  await page.getByText("Company fundamentals are available for supported equity symbols.").waitFor();
  check("crypto fundamentals report an unsupported category", await page.getByRole("heading", { name: /BTC-USD/ }).isVisible());
  await page.goto(base + "/asset/UNAVAILABLE");
  await page.getByText("No bars were supplied for this symbol and timeframe.").waitFor();
  check("missing bars get an empty state", await page.getByRole("heading", { name: "UNAVAILABLE", exact: true }).isVisible());
  if (withResearch) {
    await page.goto(base + "/asset/NVDA");
    await saved.getByRole("link", { name: "Open saved report" }).click();
    await page.getByRole("heading", { name: "NVDA Research report" }).waitFor();
    check("saved report and current asset link to one another", (await page.getByRole("link", { name: "NVDA", exact: true }).getAttribute("href")) === "/asset/NVDA");
    await page.setViewportSize({ width: 390, height: 900 });
    await page.goto(base + "/asset/NVDA");
    const narrow = [];
    for (const view of views) narrow.push(await showAssetView(view, "narrow"));
    check("all five narrow asset views fit the viewport", narrow.every(Boolean));
    await page.setViewportSize({ width: 1440, height: 1120 });
  }
  check("asset exploration makes no POST or model request", writes === 0);
  page.off("request", count);
}

async function promptFlow(priorExperiment) {
  const summary = await api("/prompts/focus/valuation");
  const version = summary.active[0], next = "v" + (Number(summary.latest.slice(1)) + 1);
  const path = "/prompts/focus/valuation/";
  const before = (await api(path + version)).text;
  await page.goto(base + "/prompts");
  await page.getByRole("heading", { name: "Prompts" }).waitFor();
  await page.goto(base + path + version);
  await page.getByRole("button", { name: "New version from " + version }).click();
  const editor = page.getByLabel("Prompt text");
  await editor.fill(await editor.inputValue() + "\nState the main valuation risk in one sentence.\n");
  await page.getByLabel("Notes").fill("smoke test edit");
  await page.getByRole("button", { name: "Save as new version" }).click();
  await page.waitForURL(base + path + next);
  check("prompt creates the next immutable version", (await api(path + version)).text === before);
  check("prompt version remains inactive before confirmation", (await api("/prompts/focus/valuation")).active.join() === version);
  await page.getByRole("checkbox", { name: "valuation", exact: true }).check();
  await page.getByRole("button", { name: "Preview change" }).click();
  const confirm = page.getByRole("button", { name: "Confirm", exact: true });
  await confirm.waitFor();
  check("prompt confirmation requires acknowledgement", await confirm.isDisabled());
  await page.getByLabel("I understand this starts a new experiment.").check();
  await confirm.click();
  await page.getByText("now use " + next, { exact: false }).waitFor();
  const id = await startRun();
  const detail = await api("/runs/" + id);
  check("prompt activation produces a different experiment", detail.run.experiment_id !== priorExperiment);
  check("activated prompt appears in the saved report", detail.reports.find((report) => report.agent === "valuation")?.prompt_id.endsWith("focus@" + next));
}

async function seeded() {
  await assetWorkspace(true);
  let historyRequests = 0;
  page.on("request", (request) => { if (request.url().includes("/api/history/")) historyRequests += 1; });
  const nav = page.getByRole("navigation", { name: "Research views" });
  const tab = (name) => nav.getByRole("link", { name, exact: true });
  const fixture = await api("/runs/r1-swing");
  const primary = fixture.forecasts.find((f) => f.is_primary);
  const change = (primary.p50 / primary.price_now - 1) * 100;
  const targetDelta = (change > 0 ? "+" : change < 0 ? "−" : "") + Math.abs(change).toFixed(2) + "%";

  await openReport("r1-swing");
  check("all five primary views are available", await nav.getByRole("link").count() === 5);
  check("overview shows saved thesis, probability, confidence and recorded median change",
    await page.getByRole("heading", { name: "Investment thesis" }).isVisible() &&
    await page.getByRole("heading", { name: "Analyst positions" }).isVisible() &&
    await page.getByText("Probability of an up move", { exact: true }).isVisible() &&
    await page.getByText("Model-reported confidence", { exact: true }).isVisible() &&
    await page.locator(".overview-metrics .price-change").innerText() === targetDelta);
  check("first-load conclusion and uncertainty fit in the desktop viewport", await page.locator(".overview-grid").evaluate(
    (el) => el.getBoundingClientRect().bottom <= innerHeight,
  ));
  check("saved report opening does not request supplemental history", historyRequests === 0);

  const positions = page.getByRole("region", { name: "Analyst disagreement" });
  await positions.getByRole("link", { name: "Technical", exact: true }).focus();
  await page.keyboard.press("Enter");
  await page.waitForURL(/view=analysts&analyst=technical$/);
  const analyst = page.getByRole("article", { name: "Technical analyst report" });
  await analyst.waitFor();
  check("one selected analyst shows original reasoning, readable metrics, scenarios and levels",
    await page.locator(".selected-analyst").count() === 1 &&
    await analyst.getByText("The fixture bars provide price", { exact: false }).isVisible() &&
    await analyst.getByText("RSI (14 periods)", { exact: true }).isVisible() &&
    await analyst.getByRole("heading", { name: "Analyst scenarios" }).isVisible() &&
    await analyst.getByRole("heading", { name: "Key price levels" }).isVisible() &&
    !(await analyst.locator(".finding-list").innerText()).includes("get_indicators"));
  await analyst.locator(".inline-list a").first().click();
  const evidence = page.getByRole("region", { name: "Selected snapshot" });
  await evidence.locator(".evidence-facts").waitFor();
  check("analyst evidence opens the selected record in the workspace",
    await tab("Data & Evidence").getAttribute("aria-current") === "page" &&
    await evidence.getByText("Used by", { exact: true }).isVisible() &&
    await page.getByRole("heading", { name: /NVDA Research report/ }).isVisible());
  await evidence.getByRole("link", { name: /Open snapshot #/ }).click();
  await page.getByRole("heading", { name: /Snapshot #/ }).waitFor();
  check("standalone snapshot preserves source and report backlink",
    await page.getByRole("link", { name: "Yahoo Finance" }).isVisible() &&
    await page.getByRole("link", { name: "Back to report evidence" }).isVisible());
  await page.getByRole("link", { name: "Back to report evidence" }).click();

  await tab("Debate").click();
  await page.getByRole("heading", { name: "Judge’s conclusion" }).waitFor();
  check("debate shows all turns, opposing points and judge conclusion",
    await page.locator(".debate-timeline > li").count() === 3 &&
    await page.getByText("Valuation can overwhelm momentum.").isVisible() &&
    await page.getByRole("heading", { name: "Judge’s conclusion" }).isVisible());

  await tab("Forecast").click();
  const forecast = page.locator("#forecast");
  await forecast.getByRole("heading", { name: "Forecast and baselines" }).waitFor();
  check("forecast has the saved fan and all four baselines",
    await forecast.locator("figure svg path.band").count() === 1 && await forecast.locator(".forecast-table tbody tr").count() === 5);
  check("forecast median change agrees with recorded prices",
    await forecast.locator(".forecast-metrics > div").nth(2).locator(".price-change").innerText() === targetDelta &&
    await forecast.locator(".forecast-table tbody tr").first().locator(".price-change").innerText() === targetDelta);
  check("uncertainty is explained next to the fan",
    await forecast.getByText("P10–P90 contains the middle 80%", { exact: false }).isVisible());
  const p50 = forecast.locator("tbody tr").first().locator("details.prov").nth(1);
  await p50.locator("summary").click();
  check("P50 provenance names the saved forecaster and parameters", (await p50.innerText()).includes("monte_carlo_gbm@") &&
    (await p50.innerText()).includes("params"));
  await p50.getByRole("link", { name: /snapshot #\d+/i }).first().click();
  await page.getByRole("heading", { name: /Snapshot #/ }).waitFor();
  check("price snapshot shows the saved input value", await page.getByText("Recorded input price", { exact: true }).isVisible());
  await page.getByRole("link", { name: "Back to report evidence" }).click();

  const snapshotList = page.getByRole("navigation", { name: "Saved snapshots by domain" });
  const domains = snapshotList.locator(".snapshot-domain");
  await domains.first().waitFor();
  const seen = new Set();
  for (const group of await domains.all()) {
    const href = await group.getAttribute("href");
    await group.click();
    await page.waitForURL((url) => url.pathname + url.search === href);
    await page.waitForFunction((target) =>
      document.querySelector('.snapshot-domain[aria-current="true"]')?.getAttribute("href") === target, href);
    const links = await snapshotList.locator(".snapshot-item").evaluateAll((items) => items.map((item) => item.getAttribute("href")));
    for (const link of links) seen.add(link);
  }
  check("all saved snapshots are selectable by financial domain",
    seen.size === fixture.snapshots.length && fixture.snapshots.every(({ id }) => seen.has(`/run/r1-swing?view=evidence&snapshot=${id}`)));
  await domains.filter({ hasText: "Fundamentals" }).click();
  await evidence.getByText("Market capitalization", { exact: true }).waitFor();
  check("evidence displays human-readable fields, timestamps and source",
    await evidence.getByText("Recorded as of", { exact: true }).isVisible() &&
    await evidence.getByText("Fetched", { exact: true }).isVisible() &&
    await evidence.getByRole("link", { name: "Yahoo Finance" }).isVisible());

  await tab("Forecast").click();
  await page.locator("summary").filter({ hasText: "Supplemental market history" }).click();
  await page.getByRole("button", { name: "Load market history", exact: true }).click();
  await page.getByRole("img", { name: "Supplemental adjusted market closes" }).waitFor();
  check("supplemental market history loads only on explicit action", historyRequests === 1);
  await page.getByRole("link", { name: "NVDA history" }).click();
  await page.waitForURL(/\/runs\?ticker=NVDA$/);
  await page.getByRole("link", { name: "NVDA report", exact: true }).first().waitFor();
  check("ticker-filtered history shows only matching reports",
    (await page.locator(".history-table tbody th").allTextContents()).every((row) => row.includes("NVDA")));

  await openReport("legacy-r1-review");
  check("sparse imported run states when a verdict is missing", await page.getByText("No committee verdict was saved.").isVisible());
  await tab("Forecast").click();
  await page.getByText("No forecast path was saved.").waitFor();
  check("sparse imported run keeps outcome and missing fan", await page.getByText("No forecast path was saved.").isVisible() &&
    await page.getByText("Outcome evaluated", { exact: false }).isVisible());
  await tab("Data & Evidence").click();
  const missingEvidence = page.getByText("The imported record does not contain source snapshots.");
  await missingEvidence.waitFor();
  check("sparse imported run explains the evidence gap", await missingEvidence.isVisible());

  await openReport("r1-partial");
  check("overview distinguishes failed and absent analysts",
    await positions.getByText("3/5 available").isVisible() && await positions.getByText("Failed", { exact: true }).isVisible() &&
    await positions.getByText("Missing", { exact: true }).isVisible());
  await positions.getByRole("link", { name: "Valuation", exact: true }).click();
  const failed = page.getByRole("article", { name: "Valuation analyst report" });
  await failed.waitFor();
  check("failed analyst shows the error and keeps partial analysis behind disclosure",
    await failed.getByText("Fixture analyst timeout", { exact: false }).isVisible() &&
    !(await failed.getByRole("heading", { name: "Analyst scenarios" }).isVisible()) &&
    !(await failed.getByText("Model-reported confidence").isVisible()) &&
    await failed.getByText("Saved partial output", { exact: true }).isVisible());
  await failed.getByText("Saved partial output", { exact: true }).click();
  check("partial report content is still accessible", await failed.getByRole("heading", { name: "Analyst scenarios" }).isVisible());
  await page.getByRole("navigation", { name: "Select analyst" }).getByRole("link", { name: /Macro/ }).click();
  const missingAnalyst = page.getByText("No report was saved for this analyst.");
  await missingAnalyst.waitFor();
  check("absent analyst has an explicit empty state", await missingAnalyst.isVisible());

  await tab("Forecast").click();
  const partialPrice = page.locator(".forecast-table tbody tr").first().locator("details.prov").nth(1);
  await partialPrice.locator("summary").click();
  check("missing snapshot is labelled without a dead link", (await partialPrice.innerText()).includes("unavailable") &&
    await partialPrice.getByRole("link", { name: /snapshot #/i }).count() === 0);
  await openReport("r1-scalp");
  check("scalp overview flags the recorded volatility fallback", await page.getByText("Data quality · Volatility fallback", { exact: true }).isVisible());
  await tab("Forecast").click();
  await page.getByRole("heading", { name: "Forecast and baselines" }).waitFor();
  check("scalp forecast names the fallback input", await page.getByText("Used per-bar 1m over 5d", { exact: false }).isVisible());
  await tab("Debate").click();
  const noDebate = page.getByText("Debate was not part of this pipeline.");
  await noDebate.waitFor();
  check("scalp explains why there is no debate", await noDebate.isVisible());

  await page.setViewportSize({ width: 390, height: 900 });
  await openReport("r1-swing");
  check("narrow workspace has no page-width overflow", await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await tab("Data & Evidence").click();
  await evidence.locator(".evidence-facts").waitFor();
  check("narrow navigation can reach the evidence view", await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.setViewportSize({ width: 1440, height: 1120 });

  const before = (await api("/runs?limit=1000")).runs.length;
  const id = await runWithInterruptedProgress();
  const stored = await api("/runs/" + id);
  check("mock launch stores a tagged report", stored.run.tags.includes("mock") && stored.excluded_from_headline.includes("mock") &&
    (await api("/runs?limit=1000")).runs.length === before + 1);

  await page.getByRole("link", { name: "Advanced", exact: true }).click();
  await page.getByRole("heading", { name: "Advanced details" }).waitFor();
  check("diagnostics are available outside the primary views", await page.getByRole("heading", { name: "Advanced details" }).isVisible() &&
    await nav.getByRole("link").count() === 5 && await nav.locator('[aria-current="page"]').count() === 0);
  await page.getByRole("button", { name: "Replay this run" }).click();
  await page.getByText("Replay complete", { exact: true }).waitFor();
  check("replay completes, retains original report link and creates no saved run", await page.getByRole("heading", { name: "Analysis replay" }).isVisible() &&
    (await page.getByRole("link", { name: "saved report" }).getAttribute("href")) === "/run/" + id &&
    (await api("/runs?limit=1000")).runs.length === before + 1);

  await page.goto(base + "/evaluation");
  await page.getByRole("heading", { name: "Evaluation" }).waitFor();
  await page.getByText("Headline statistics only", { exact: false }).waitFor();
  check("Evaluation preserves headline and exclusion reporting", (await page.locator("main").innerText()).includes("Headline statistics only"));
  await page.goto(base + "/experiments");
  await page.getByRole("heading", { name: "Experiments" }).waitFor();
  await page.locator("input[name=a]").nth(0).check();
  await page.locator("input[name=b]").nth(1).check();
  await page.getByRole("heading", { name: /Differences/ }).waitFor();
  check("experiment diff remains available", true);
  await page.goto(base + "/experiments/" + stored.run.experiment_id);
  await page.getByRole("heading", { name: "Experiment " + stored.run.experiment_id }).waitFor();
  await promptFlow(stored.run.experiment_id);
  await labViews();
}

async function managed() {
  const desktop = { width: 1440, height: 1120 }, narrow = { width: 390, height: 900 };
  const status = page.getByRole("region", { name: "Execution status" });
  const dialogue = page.getByRole("dialog");
  const analyst = page.getByRole("navigation", { name: "Live analysts" });
  let posted = 0;
  page.on("request", (request) => {
    if (request.method() === "POST" && new URL(request.url()).pathname === "/api/analysis/jobs") posted++;
  });
  async function openLaunch() {
    await page.goto(base + "/asset/NVDA");
    await page.getByRole("button", { name: "Run Analysis", exact: true }).click();
    await dialogue.getByLabel("Execution profile").waitFor();
  }
  async function both(name) {
    await capture("desktop-" + name);
    await page.setViewportSize(narrow);
    await capture("narrow-" + name);
    const fits = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    await page.setViewportSize(desktop);
    return fits;
  }

  await openLaunch();
  check("the dialog defaults to a scripted mock profile", await dialogue.getByLabel("Execution profile").inputValue() === "mock");
  await dialogue.getByLabel("Execution profile").selectOption("gemini-swing");
  await dialogue.getByLabel("Forecast horizon").selectOption("1W");
  const configFits = await both("01-configuration");
  await dialogue.getByRole("button", { name: "Preview analysis" }).click();
  await dialogue.getByText("Remaining tracked budget").waitFor();
  check("Gemini cost preview displays a configured model and requires consent",
    await dialogue.getByRole("button", { name: "Confirm and start" }).isDisabled() &&
    await dialogue.getByText("Configured · connectivity unverified").isVisible() &&
    await dialogue.getByText("Conservative Search allowance").isVisible() &&
    await dialogue.getByText("Observed median · tracked").isVisible() && posted === 0);
  const costFits = await both("02-cost-confirmation");
  check("configuration and cost confirmation fit on a narrow viewport", configFits && costFits);
  await dialogue.getByRole("button", { name: "Back to configuration" }).click();
  await dialogue.getByLabel("Execution profile").selectOption("local-swing");
  await dialogue.getByLabel("Forecast horizon").selectOption("1W");
  await dialogue.getByLabel("Mark as a verification run", { exact: false }).check();
  await dialogue.getByRole("button", { name: "Preview analysis" }).click();
  await dialogue.getByText("Local execution has no provider charge", { exact: false }).waitFor();

  let dropped = false;
  const resume = [];
  const streamRoute = "**/api/runs/*/events?after=*";
  const intercept = async (route) => {
    const url = new URL(route.request().url());
    if (dropped) {
      resume.push(url.searchParams.get("after"));
      return route.continue();
    }
    dropped = true;
    const id = url.pathname.split("/").at(-2);
    const ev = { type: "run_started", seq: 1, run_id: id, ts: 1 };
    await route.fulfill({ contentType: "text/event-stream", body: "id: 1\nevent: run_started\ndata: " + JSON.stringify(ev) + "\n\n" });
  };
  await page.route(streamRoute, intercept);
  await dialogue.getByLabel("I approve this run", { exact: false }).check();
  await dialogue.getByRole("button", { name: "Confirm and start" }).click();
  await page.waitForURL("**/analysis/*");
  const success = page.url().split("/").at(-1);
  await page.getByText("The business case depends", { exact: false }).waitFor();
  check("live workspace shows reasoning and key findings as an analyst completes",
    await status.getByText("In progress", { exact: true }).isVisible() &&
    await page.getByText("Recorded fundamentals establish a profitability reference.", { exact: true }).isVisible());
  check("managed SSE reconnects with the last sequence", dropped && resume.includes("1"), resume.join(","));
  check("running job shows stages from its event stream", await page.getByRole("list", { name: "Reported stages" })
    .getByText("Analyst research").isVisible());
  const liveFits = await both("03-live-analyst-results");
  await page.getByRole("link", { name: "Open saved report" }).waitFor();
  check("a confirmed request creates one completed saved report", posted === 1 &&
    (await api("/analysis/jobs/" + success)).state === "completed");
  const completionFits = await both("04-successful-completion");
  await page.unroute(streamRoute, intercept);
  await page.getByRole("link", { name: "Open saved report" }).click();
  await page.getByRole("heading", { name: "NVDA Research report" }).waitFor();
  check("the saved report links forecasts and evidence from the managed job",
    (await api("/runs/" + success)).run.tags.includes("smoke") &&
    await page.getByRole("link", { name: "Data & Evidence", exact: true }).isVisible());

  await openLaunch();
  await dialogue.getByLabel("Execution profile").selectOption("local-swing");
  await dialogue.getByLabel("Thinking preset").selectOption("deep");
  await dialogue.getByLabel("Mark as a verification run", { exact: false }).check();
  await dialogue.getByRole("button", { name: "Preview analysis" }).click();
  await dialogue.getByLabel("I approve this run", { exact: false }).check();
  await dialogue.getByRole("button", { name: "Confirm and start" }).click();
  await page.waitForURL("**/analysis/*");
  await status.getByText("Complete with gaps", { exact: true }).waitFor();
  await analyst.getByRole("button", { name: "Valuation Failed" }).click();
  check("a partial job retains reports and identifies the failed analyst",
    await page.getByText("The analyst did not return a usable report.", { exact: true }).isVisible() &&
    await page.getByRole("link", { name: "Open saved report" }).isVisible());
  const partialFits = await both("05-partial-failure");

  await page.getByRole("link", { name: "Asset workspace" }).click();
  await page.getByRole("region", { name: "Analysis activity" }).getByRole("link", { name: "Interrupted" }).click();
  await page.getByText("The server stopped before this analysis finished", { exact: false }).waitFor();
  check("a restarted job is discoverable and incomplete billing is visible",
    await page.getByText("Provider billing may include a call", { exact: false }).isVisible() &&
    !(await page.getByRole("link", { name: "Open saved report" }).isVisible()));
  const interruptedFits = await both("06-interrupted-recovery");
  check("active, completed, partial and interrupted layouts fit the narrow viewport",
    liveFits && completionFits && partialFits && interruptedFits);
  await page.goto(base + "/runs?view=jobs&ticker=NVDA&state=interrupted");
  await page.getByRole("region", { name: "Analysis jobs" }).getByText("Interrupted", { exact: true }).waitFor();
  check("Lab job filter recovers an interrupted job without a report",
    await page.getByRole("region", { name: "Analysis jobs" }).getByText("Unavailable", { exact: true }).isVisible());
  await both("r4-interrupted-job-history");

  await openLaunch();
  await dialogue.getByLabel("Execution profile").selectOption("local-swing");
  await dialogue.getByLabel("Mark as a verification run", { exact: false }).check();
  await dialogue.getByRole("button", { name: "Preview analysis" }).click();
  await dialogue.getByLabel("I approve this run", { exact: false }).check();
  await dialogue.getByRole("button", { name: "Confirm and start" }).click();
  await page.getByRole("button", { name: "Cancel analysis" }).click();
  await status.getByText("Cancelled", { exact: true }).waitFor();
  check("cancellation settles without a saved report", !(await page.getByRole("link", { name: "Open saved report" }).isVisible()));
}

try {
  if (mode === "v2") await v2Checks({ page, base, check, api, capture, ignoreConsole: (url) => expectedConsole.add(url) });
  else await (mode === "fresh" ? fresh() : mode === "managed" ? managed() : seeded());
} catch (e) {
  check("no exception", false, String(e).slice(0, 900));
} finally {
  await browser.close();
}
check("zero Chrome console errors", errors.length === 0, errors.join(" | "));
check("zero external browser requests", external.length === 0, external.join(" | "));
const ok = results.every((result) => result.ok);
console.log(JSON.stringify({ mode, ok, passed: results.filter((result) => result.ok).length, total: results.length, results }));
process.exit(ok ? 0 : 1);
