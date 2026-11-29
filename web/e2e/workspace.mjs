export async function v2Checks({ page, base, api, check, capture, ignoreConsole }) {
  const heading = (name) => page.getByRole("heading", { name, exact: true });
  const main = page.getByRole("main");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  const appearance = (name) => page.getByRole("group", { name: "Appearance" }).getByRole("radio", { name, exact: true });
  const mode = (name) => page.getByRole("group", { name: "Interface mode" }).getByRole("radio", { name, exact: true });
  const rootTheme = (value) => page.waitForFunction((theme) => document.documentElement.dataset.theme === theme, value);
  const fit = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
  const systemTheme = process.env.SEXTANT_SMOKE_THEME === "dark" ? "dark" : "light";
  const desktop = { width: 1440, height: 1120 };

  await page.goto(base + "/");
  await heading("Financial research workspace").waitFor();
  const market = page.getByRole("region", { name: "Market overview" });
  await market.getByText("Recorded fixture data", { exact: true }).first().waitFor();
  const nvda = await api("/history/NVDA?interval=1d&period=1mo&limit=24");
  const latest = nvda.candles.at(-1);
  const quote = await market.locator(".market-quote").first().innerText();
  check("Home market quote matches the latest recorded bar and advertises its source",
    quote.includes(latest.close.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })) && quote.includes("Yahoo Finance"));
  await capture("v2-desktop-home");
  const quickStart = page.getByRole("region", { name: "Analyze a ticker" });
  await quickStart.getByRole("link", { name: /NVDA NVIDIA/ }).click();
  await main.getByRole("form", { name: "Configure analysis" }).getByLabel("Forecast horizon").waitFor();
  check("Home quick start opens the preselected analysis form", page.url().endsWith("/analysis?ticker=NVDA"));

  const overview = [
    ["Home", "/", "Financial research workspace"], ["Explore", "/explore", "Explore"],
    ["AI Analysis", "/analysis", "AI Analysis"], ["Watchlist", "/watchlist", "Watchlist"],
    ["Reports", "/reports", "Reports"], ["Research Lab", "/runs", "Research history"],
    ["Evaluation", "/evaluation", "Evaluation"], ["Plugins", "/tools", "Plugins"], ["Settings", "/settings", "Settings"],
  ];
  for (const [name, path, title] of overview) {
    await nav.getByRole("link", { name, exact: true }).click();
    await heading(title).waitFor();
    check(`Sidebar opens ${name}`, new URL(page.url()).pathname === path);
  }
  const researchToggle = page.getByRole("button", { name: /^Interface mode/ });
  check("Standard is the initial interface preference", await mode("Standard").isChecked());
  await researchToggle.click();
  await page.reload();
  check("Research mode persists after reload", await mode("Research").isChecked() &&
    (await researchToggle.getAttribute("aria-pressed")) === "true");
  await mode("Standard").check();

  await appearance("Dark").check();
  await rootTheme("dark");
  await page.emulateMedia({ colorScheme: "light" });
  const script = /\/assets\/[^/]+\.js$/;
  let resumeScript;
  const gate = new Promise((resolve) => { resumeScript = resolve; });
  const delayScript = async (route) => { await gate; await route.continue(); };
  await page.route(script, delayScript);
  try {
    await page.reload({ waitUntil: "commit" });
    await rootTheme("dark");
    await page.locator("#root").waitFor({ state: "attached" });
    check("Saved appearance is applied before the app JavaScript runs",
      await page.evaluate(() => document.querySelector("#root")?.children.length === 0 &&
        getComputedStyle(document.documentElement).colorScheme === "dark"));
  } finally {
    resumeScript();
    await page.unroute(script, delayScript);
  }
  await heading("Settings").waitFor();
  await rootTheme("dark");
  check("Explicit Dark overrides a light system and persists after reload", await appearance("Dark").isChecked());
  await appearance("Light").check();
  await page.emulateMedia({ colorScheme: "dark" });
  await page.reload();
  await rootTheme("light");
  check("Explicit Light overrides a dark system and persists after reload", await appearance("Light").isChecked());
  await appearance("System").check();
  await rootTheme("dark");
  await page.emulateMedia({ colorScheme: "light" });
  await rootTheme("light");
  await page.reload();
  check("System follows operating-system changes and persists after reload", await appearance("System").isChecked());
  await page.emulateMedia({ colorScheme: systemTheme });
  await rootTheme(systemTheme);
  await capture("v2-desktop-settings");

  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await page.reload();
  check("Collapsed sidebar keeps named links and persists", await page.getByRole("button", { name: "Expand sidebar" }).isVisible() &&
    await nav.getByRole("link", { name: "Explore", exact: true }).isVisible());
  await page.getByRole("button", { name: "Expand sidebar" }).click();

  await page.keyboard.press("Control+k");
  const search = page.getByRole("dialog", { name: "Search assets" });
  const field = search.getByRole("searchbox", { name: "Find an asset" });
  await field.waitFor();
  await page.waitForFunction(() => document.activeElement?.getAttribute("type") === "search");
  await page.keyboard.press("Escape");
  check("Escape closes global search", !(await search.isVisible()));
  await page.keyboard.press("Control+k");
  await field.fill("NVIDIA");
  await search.getByRole("heading", { name: "Matching assets", exact: true }).waitFor();
  await search.getByRole("link", { name: /NVDA NVIDIA/ }).waitFor();
  await field.press("Enter");
  await heading("NVDA NVIDIA").waitFor();
  await page.waitForFunction(() => JSON.parse(localStorage.getItem("sextant:recent-assets") ?? "[]").includes("NVDA"));
  const watch = page.getByRole("button", { name: "Watch NVDA" });
  await watch.click();
  check("Global search opens an asset by keyboard and watch status is announced",
    page.url().endsWith("/asset/NVDA") && await page.getByText("NVDA added to watchlist", { exact: true }).isVisible());
  await page.reload();
  await heading("NVDA NVIDIA").waitFor();
  check("Watchlist entry survives reload", (await watch.getAttribute("aria-pressed")) === "true");
  await page.goto(base + "/watchlist");
  await main.getByRole("link", { name: "NVDA", exact: true }).waitFor();
  await main.getByRole("button", { name: "Watch NVDA" }).click();
  await heading("Your watchlist is empty").waitFor();
  await page.goto(base + "/");
  check("Recently viewed assets appear on Home", await page.getByRole("region", { name: "Recently viewed assets" })
    .getByRole("link", { name: "NVDA", exact: true }).isVisible());

  await page.goto(base + "/reports");
  const reportSearch = main.getByRole("searchbox", { name: "Search by ticker" });
  await reportSearch.fill("nvda");
  await page.getByRole("button", { name: "Search reports" }).click();
  await page.waitForURL("**/reports?ticker=NVDA");
  await main.locator(".product-list a").first().waitFor();
  check("Report search filters by ticker on the server", (await main.locator(".product-row-text strong").allTextContents()).every((ticker) => ticker === "NVDA"));
  await reportSearch.fill("UNLISTED");
  await page.getByRole("button", { name: "Search reports" }).click();
  await heading("No reports for UNLISTED").waitFor();
  await page.getByRole("button", { name: "Clear filter" }).click();
  await page.waitForURL("**/reports");

  await page.goto(base + "/run/r1-swing");
  await heading("Executive summary").waitFor();
  check("Standard report shows the saved forecast and gates advanced tabs behind disclosure",
    await heading("Forecast distribution").isVisible() && !(await main.getByRole("link", { name: "Advanced", exact: true }).isVisible()));
  await capture("v2-desktop-report");
  await main.getByText("More research detail", { exact: true }).click();
  await main.getByRole("link", { name: "Analysts", exact: true }).click();
  await main.getByRole("article", { name: /analyst report/ }).waitFor();
  await page.goto(base + "/run/r1-swing#analyst-technical");
  await main.getByRole("article", { name: "Technical analyst report" }).waitFor();
  await main.getByRole("link", { name: "Data & Evidence", exact: true }).click();
  await page.getByRole("region", { name: "Selected snapshot" }).waitFor();
  check("Legacy report fragment and saved evidence remain navigable", page.url().includes("view=evidence"));
  await capture("v2-desktop-report-evidence");
  await researchToggle.click();
  check("Research mode exposes expert report views", await main.getByRole("link", { name: "Advanced", exact: true }).isVisible());
  await researchToggle.click();

  const widths = [390, 768, 1280, 1920];
  for (const width of widths) {
    await page.setViewportSize({ width, height: 930 });
    const overflow = [];
    for (const [, path, title] of [...overview, ["Asset", "/asset/NVDA", "NVDA NVIDIA"], ["Report", "/run/r1-swing", "Executive summary"]]) {
      await page.goto(base + path);
      await heading(title).waitFor();
      await main.locator(".loading-state").first().waitFor({ state: "hidden" });
      if (!(await fit())) overflow.push(path);
    }
    check(`All destinations fit at ${width}px`, overflow.length === 0, overflow.join(", "));
  }
  await page.setViewportSize({ width: 390, height: 930 });
  await page.goto(base + "/prompts/focus/valuation/v1");
  await page.getByRole("button", { name: "New version from v1" }).click();
  await page.getByRole("textbox", { name: "Prompt text" }).waitFor();
  check("Prompt editor fits at 390px", await fit());
  await page.goto(base + "/");
  await market.getByText("Recorded fixture data", { exact: true }).first().waitFor();
  await capture("v2-narrow-home");
  await page.getByRole("button", { name: "Open navigation" }).click();
  const drawer = page.getByRole("dialog", { name: "Navigation menu" });
  await drawer.getByRole("link", { name: "AI Analysis", exact: true }).click();
  await heading("AI Analysis").waitFor();
  check("Mobile drawer navigates and closes", !(await drawer.isVisible()));

  const lookup = new URL("/api/tickers/search?remote=false&q=", base).href;
  let release;
  const blocked = new Promise((resolve) => { release = resolve; });
  const failing = async (route) => {
    await blocked;
    await route.fulfill({ status: 503, json: { detail: "Fixture search failure" } });
  };
  ignoreConsole(lookup);
  await page.route(lookup, failing);
  await page.goto(base + "/explore");
  await main.getByText("Loading…", { exact: true }).waitFor();
  check("Asset lookup shows a loading state", await main.getByRole("status").isVisible());
  release();
  await main.getByRole("alert").getByText(/Fixture search failure/).waitFor();
  await page.unroute(lookup, failing);
  await main.getByRole("button", { name: "Try again", exact: true }).click();
  await heading("Browse assets").waitFor();
  check("Asset lookup recovers after retry", !(await main.getByRole("alert").isVisible()));

  const starts = [];
  page.on("request", (request) => {
    if (request.method() === "POST") starts.push(new URL(request.url()).pathname);
  });
  await page.setViewportSize(desktop);
  await page.goto(base + "/analysis");
  await main.getByRole("link", { name: /NVDA NVIDIA/ }).click();
  const launch = main.getByRole("form", { name: "Configure analysis" });
  const profile = launch.getByLabel("Analysis profile");
  await profile.waitFor();
  check("Standard config defaults to the scripted demo and a one-month forecast",
    await profile.inputValue() === "mock" && await launch.getByLabel("Forecast horizon").inputValue() === "1M");
  await launch.getByRole("button", { name: "Preview analysis" }).click();
  const review = main.getByRole("form", { name: "Review and confirm" });
  await review.getByText("Model charges", { exact: true }).waitFor();
  check("Demo review shows fixture data and makes no execution request", starts.length === 0 &&
    await review.getByText("Recorded fixture data", { exact: true }).isVisible());
  await capture("v2-desktop-demo-review");
  await review.getByRole("button", { name: "Start mock analysis" }).click();
  await page.waitForURL(/\/run\/[0-9a-f]{32}$/);
  await heading("Executive summary").waitFor();
  const saved = await api("/runs/" + page.url().split("/").at(-1));
  check("Confirming a demo makes one mock request and records the excluded sample",
    starts.join(",") === "/api/runs" && saved.run.tags.includes("mock") && saved.excluded_from_headline.includes("mock"));

  await page.goto(base + "/tools?view=data");
  const inventory = main.getByRole("region", { name: "Data providers" });
  await inventory.waitFor();
  check("Provider inventory shows offline state and SEC capabilities",
    await inventory.getByRole("row", { name: /Sec.*statements.*Offline/i }).isVisible());

  await page.evaluate(() => localStorage.setItem("sextant:interface", JSON.stringify("research")));
  await page.goto(base + "/analysis");
  await main.getByRole("link", { name: /NVDA NVIDIA/ }).click();
  await main.getByLabel("Research pipeline").selectOption("swing_default");
  await main.getByLabel("Forecast horizon").selectOption("1M");
  const dataProfile = main.getByLabel("Research data profile");
  await dataProfile.selectOption("multi_source_full");
  await main.getByRole("button", { name: "Preview analysis" }).click();
  await main.getByText("Multi source full", { exact: true }).waitFor();
  await main.getByRole("button", { name: "Start mock analysis" }).click();
  await page.waitForURL(/\/run\/[0-9a-f]{32}$/);
  await heading("Committee view").waitFor();
  const enriched = await api("/runs/" + page.url().split("/").at(-1));
  check("Research profile persists and records coverage for all four domains",
    enriched.research_data?.profile === "multi_source_full" && Object.keys(enriched.research_data.domains).length === 4);
  await page.goto(page.url() + "?view=evidence");
  await heading("Research data coverage").waitFor();
  check("Report evidence shows profile coverage and snapshot links", await main.getByRole("link", { name: "Inspect evidence" }).count() > 0);
}
