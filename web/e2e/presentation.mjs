import { mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { join, dirname } from "node:path";
import { chromium } from "playwright-core";

const [base, root, archived] = process.argv.slice(2);
const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2,
  timezoneId: "UTC", acceptDownloads: true });
await page.route("**/*", (route) => new URL(route.request().url()).origin === base ? route.continue() : route.abort());
await page.addInitScript(() => localStorage.setItem("sextant:interface", JSON.stringify("research")));
const shots = [];
const errors = [];
page.on("pageerror", error => errors.push(String(error)));

async function capture(path, evidence, fullPage = false) {
  const dest = join(root, "screenshots", path + ".png");
  await mkdir(dirname(dest), { recursive: true });
  await page.evaluate(() => document.fonts.ready);
  if (!path.includes("analysis-in-progress") && !path.includes("tool-activity")) {
    await page.locator(".workspace-data-skeleton").first().waitFor({state: "hidden", timeout: 15000});
  }
  await page.screenshot({ path: dest, fullPage, animations: "disabled" });
  shots.push({ file: "screenshots/" + path + ".png", evidence, full_page: fullPage });
  console.log(path);
}

async function go(path, selector) {
  await page.goto(base + path, { waitUntil: "domcontentloaded" });
  await selector().waitFor({ timeout: 20000 });
}

const heading = (name) => page.getByRole("heading", { name, exact: true });
async function post(path, body) {
  const result = await fetch(base + "/api" + path, {method: "POST", headers: {
    "content-type": "application/json", origin: base,
  }, body: JSON.stringify(body)});
  if (!result.ok) throw new Error(path + " " + result.status);
  return result.json();
}

async function exportRun(run, filename) {
  const response = await fetch(base + "/api/runs/" + run + "/export");
  if (!response.ok) throw new Error("export " + response.status);
  await writeFile(join(root, "validation", filename), new Uint8Array(await response.arrayBuffer()));
}

try {
  await mkdir(join(root, "validation"), { recursive: true });
  const diagrams = (await readdir(join(root, "diagrams"))).filter((name) => name.endsWith(".svg"));
  for (const name of diagrams) {
    const svg = await readFile(join(root, "diagrams", name), "utf8");
    const render = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2 });
    await render.setContent("<style>body{margin:0}svg{display:block}</style>" + svg);
    await render.evaluate(() => document.fonts.ready);
    await render.locator("svg").screenshot({ path: join(root, "diagrams", name.replace(".svg", ".png")) });
    await render.close();
  }
  await go("/", () => page.getByRole("link", { name: "Explore" }).first());
  await capture("overview/dashboard", "Recorded workspace");
  await go("/explore", () => heading("Browse assets"));
  await capture("overview/discovery", "Curated discovery in recorded workspace");
  await go("/asset/NVDA", () => heading("Price and volume"));
  const watch = page.getByRole("button", {name: /^(add to )?watch( NVDA)?$/i});
  if (await watch.count()) await watch.first().click();
  await go("/watchlist", () => heading("Watchlist"));
  await capture("overview/watchlist", "Recorded watchlist");
  await go("/asset/NVDA", () => page.getByRole("img", {name: "Adjustable candlestick and volume chart"}));
  await capture("overview/nvda", "Recorded Yahoo canonical bars");
  await go("/asset/BTC-USD", () => page.getByRole("img", {name: "Adjustable candlestick and volume chart"}));
  await capture("overview/btc-usd", "Recorded cryptocurrency market");
  await go("/asset/GC%3DF", () => page.getByRole("img", {name: "Adjustable candlestick and volume chart"}));
  await capture("overview/gold-futures", "Recorded gold futures market");
  await go("/asset/NVDA?view=technical", () => page.getByLabel("Indicator overlay"));
  await page.getByLabel("Indicator overlay").selectOption("Bollinger");
  await capture("technicals/nvda-bollinger", "Recorded bars; locally calculated Bollinger bands", true);
  await go("/asset/PAM?view=technical", () => page.getByLabel("Indicator overlay"));
  await page.getByLabel("Indicator overlay").selectOption("EMA 26");
  await capture("technicals/pam-ads", "Archived Yahoo evidence replay; NYSE ADS");
  for (const asset of ["AAPL", "PAM"]) {
    await go("/asset/" + asset + "?view=fundamentals", () => page.getByRole("region", {name: "Reported financial statements"}));
    await capture("fundamentals/" + asset.toLowerCase() + "-reported", "Original filing figures loaded through a recorded adapter", true);
  }
  await go("/asset/GC%3DF?view=macro", () => page.getByLabel("Economic series"));
  await capture("macro/gold-real-yields", "Recorded FRED observations", true);
  await go("/asset/PAM?view=news", () => page.getByLabel("Filter by source"));
  await capture("news/pam-event-timeline", "Archived Alpaca and Federal Reserve event evidence replay", true);
  await go("/tools?view=data", () => page.getByRole("region", {name: "Data providers"}));
  await capture("evidence/provider-inventory", "Offline provider inventory");

  await go("/analysis?ticker=NVDA", () => page.getByLabel("Research data profile"));
  await page.getByLabel("Research data profile").selectOption("multi_source_full");
  await capture("research/configuration", "Available profiles");

  const preview = await post("/analysis/preview", { ticker: "NVDA", mode: "swing", horizon: "1W",
    profile_id: "local-swing", pipeline_id: "swing_default", think_preset: "quick", purpose: "smoke",
    data_profile: "multi_source_full" });
  const result = await post("/analysis/jobs", { preview_id: preview.preview_id, confirmed: true, request_id: crypto.randomUUID() });
  await go("/analysis/" + result.run_id, () => page.getByRole("region", { name: "Execution status" }));
  await capture("research/analysis-in-progress", "Offline fake-provider analysis");
  await page.getByRole("region", { name: "Tool activity" }).waitFor({ timeout: 30000 });
  await capture("agents/tool-activity", "Offline fake-provider execution with real tool events", true);
  await page.getByRole("link", {name: "Open saved report"}).waitFor({ timeout: 45000 });
  await go("/run/" + result.run_id + "?view=evidence", () => heading("Citation coverage"));
  await capture("evidence/fixture-citations", "Offline citation resolution", true);
  await exportRun(result.run_id, "nvda-offline-fixture.zip");

  if (archived) {
    const target = "/run/" + archived;
    await go(target, () => heading("Committee view"));
    await capture("research/pam-archived-report", "Original user-supplied live Gemini run, before this upgrade");
    const download = page.waitForEvent("download");
    await page.getByRole("link", {name: "Export research ZIP"}).click();
    await (await download).saveAs(join(root, "validation", "pam-archived-live-export.zip"));
    await capture("research/report-export", "Export control for the archived live report");
    await go(target + "?view=analysts", () => page.getByRole("navigation", {name: "Select analyst"}));
    await capture("agents/pam-analyst-findings", "Original Gemini analyst findings");
    await go(target + "?view=debate", () => heading("Judge’s conclusion"));
    await capture("agents/pam-debate-and-judge", "Original Gemini Bull, Bear and Judge outputs", true);
    await go(target + "?view=forecast", () => page.getByText(/P50/i).first());
    await capture("forecasts/pam-monte-carlo-and-baselines", "Saved live-run Monte Carlo fan and baseline forecasts", true);
    await go(target + "?view=evidence", () => heading("Research data coverage"));
    await capture("evidence/pam-live-provenance", "Archived provider observations and recorded gaps", true);
    await go(target + "?view=advanced", () => heading("Advanced details"));
    await page.getByText("Run metadata and model usage").click();
    await capture("research/pam-model-usage", "Original Gemini usage and tracked cost", true);
  }
  await go("/runs", () => page.getByRole("region", {name: "Saved research reports"}));
  await capture("research/history", "Research history with separate fixture and archived runs");
} finally {
  await writeFile(join(root, "validation", "presentation-capture.json"),
    JSON.stringify({ viewport: [1920, 1080], scale: 2, screenshots: shots, browser_errors: errors }, null, 2));
  await browser.close();
}
