"""Run the Chrome smoke tests against fresh and seeded offline databases in an isolated copy."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPY = ["api", "core", "evaluation", "mcp_server", "plugins", "prompts", "pipelines", "config",
        "tests/fixtures/sources", "web/dist"]


def free_port(port: int = 0) -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", port))
        return s.getsockname()[1]


def browser(url: str, mode: str, screenshots: Path | None) -> int:
    args = ["node", str(ROOT / "web" / "e2e" / "smoke.mjs"), url, mode]
    if screenshots:
        args.append(str(screenshots.resolve()))
    out = subprocess.run(args, cwd=ROOT / "web", capture_output=True, text=True, encoding="utf-8", timeout=600)
    print(out.stdout.strip())
    if out.stderr.strip():
        print(out.stderr.strip()[-3000:])
    return out.returncode


def wait_for_api(url: str) -> dict | None:
    for _ in range(60):
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=2) as response:
                return json.load(response)
        except OSError:
            time.sleep(0.5)
    return None


def stop(server):
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=10)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, help="optional database to copy for local review")
    ap.add_argument("--keep", action="store_true", help="keep the sandbox folder")
    ap.add_argument("--screenshots", type=Path, help="capture Chrome review images in this directory")
    ap.add_argument("--managed-screenshots", type=Path, help="capture managed analysis views in this directory")
    ap.add_argument("--port", type=int, help="optional loopback port for a stable manual demo origin")
    serve = ap.add_mutually_exclusive_group()
    serve.add_argument("--serve", action="store_true", help="serve the seeded offline copy for manual review")
    serve.add_argument("--serve-analysis", action="store_true", help="serve the seeded fake-provider copy for manual review")
    a = ap.parse_args()
    if a.port is not None and (not (a.serve or a.serve_analysis) or not 1 <= a.port <= 65535):
        ap.error("--port requires a port from 1 to 65535 and --serve or --serve-analysis")
    if not (ROOT / "web" / "dist" / "index.html").is_file():
        print("web/dist missing: run `npm run build` in web/ first")
        return 2
    try:
        port = free_port(a.port or 0)
    except OSError as exc:
        print(f"Could not reserve the demo port: {exc}")
        return 2
    box = Path(tempfile.mkdtemp(prefix="sextant-smoke-"))
    ignore = shutil.ignore_patterns("__pycache__", ".pytest_cache", "node_modules")
    for rel in COPY:
        shutil.copytree(ROOT / rel, box / rel, ignore=ignore)
    (box / "data").mkdir()
    db = box / "data" / "smoke.db"
    seed_script = box / "seed_ui_smoke.py"
    shutil.copyfile(ROOT / "scripts" / "seed_ui_smoke.py", seed_script)
    env = {**os.environ, "SEXTANT_DB": str(db), "SEXTANT_OFFLINE": "1", "MOCK_SPEED": "0.05",
           "SEXTANT_FIXTURES": str(box / "tests" / "fixtures" / "sources"), "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("FRED_API_KEY", None)
    env.pop("PYTHONPATH", None)
    for secret in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "SEXTANT_ANALYSIS_ENABLE",
                   "SEXTANT_ANALYSIS_GEMINI_SOFT_STOP"):
        env.pop(secret, None)
    uvicorn = [sys.executable, "-m", "uvicorn", "--port", str(port), "--log-level", "warning", "--no-proxy-headers"]
    srv = subprocess.Popen([*uvicorn, "api.main:app"], cwd=box, env=env)
    url = f"http://127.0.0.1:{port}"
    try:
        health = wait_for_api(url)
        if not health:
            print("API did not start")
            return 2
        if not (a.serve or a.serve_analysis):
            if browser(url, "fresh", a.screenshots) or db.exists():
                print("FAIL: fresh-install checks failed or a read created the database")
                return 1
        if a.db:
            src = sqlite3.connect(f"{a.db.resolve().as_uri()}?mode=ro", uri=True)
            dst = sqlite3.connect(db)
            try:
                src.backup(dst)
            finally:
                src.close()
                dst.close()
        subprocess.run([sys.executable, str(seed_script)], cwd=box, env=env, check=True, timeout=120)
        if a.serve:
            print(f"Offline fixture workspace at {url} (Ctrl+C to stop)", flush=True)
            return srv.wait()
        status = 0 if a.serve_analysis else browser(url, "seeded", a.screenshots)
        # the sandbox, not the repo, holds the new prompt version
        new = sorted((box / "plugins" / "agents" / "valuation" / "focus").glob("v*.md"))
        repo = sorted((ROOT / "plugins" / "agents" / "valuation" / "focus").glob("v*.md"))
        print(json.dumps({"health": health, "sandbox_focus_versions": [p.stem for p in new],
                          "repo_focus_versions": [p.stem for p in repo]}))
        if not a.serve_analysis and status == 0 and len(new) == len(repo):
            print("FAIL: the prompt edit did not land in the sandbox (the server may have imported the repo's api)")
            return 1
        if status:
            return status
        stop(srv)
        env.update(SEXTANT_ANALYSIS_ENABLE="1", SEXTANT_ANALYSIS_GEMINI_SOFT_STOP="1", LOCAL_MODEL="fixture-local",
                   LOCAL_BASE_URL="http://127.0.0.1:1234/v1", BUDGET_THB="100", USD_THB="33",
                   SEXTANT_TEST_ANALYSIS_DELAY="1.2")
        subprocess.run([sys.executable, "-m", "api.tests.fake_analysis"], cwd=box, env=env, check=True, timeout=30)
        srv = subprocess.Popen([*uvicorn, "api.tests.fake_analysis:app"], cwd=box, env=env)
        managed = wait_for_api(url)
        if not managed or managed["runs"] != "managed profiles":
            print("Fake analysis server did not start")
            return 2
        if a.serve_analysis:
            print(f"Offline fake-provider workspace at {url} (Ctrl+C to stop)", flush=True)
            return srv.wait()
        managed_status = browser(url, "managed", a.managed_screenshots)
        if managed_status:
            return managed_status
        return browser(url, "v2", a.screenshots)
    except KeyboardInterrupt:
        return 0
    finally:
        stop(srv)
        if not a.keep:
            shutil.rmtree(box, ignore_errors=True)
        else:
            print(f"sandbox kept: {box}")


if __name__ == "__main__":
    raise SystemExit(main())
