r"""Browser-level first-screen benchmark for FindMate AI (FCP / LCP / page switch).

Measurement companion to benchmarks/benchmark_performance.py (AppTest, server-side).
Requires the optional `playwright` package and a locally installed Microsoft Edge:

    pip install playwright            # measurement only; NOT in requirements.txt
    .\.venv\Scripts\python.exe benchmarks\benchmark_browser.py --dataset empty --output benchmarks/results/browser_pages_empty.json

By default the script copies the app source into a throw-away directory, starts its own
Streamlit server there (fictional data only, never the real data/findmate.db), drives it
with headless Edge through Playwright and writes a UTF-8 JSON result.  With --url it
measures an already running local instance instead.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from benchmark_performance import _summarize, environment_snapshot  # noqa: E402

PASS_PAGE_SECONDS = 2.0  # NFR-PERF-002
VIEWPORT = {"width": 1440, "height": 900}
COPY_ITEMS = ["app.py", "config.py", "ai", "database", "data", "frontend", "utils", ".streamlit"]

# marker = unique H1 text of the page hero (the sidebar label alone is not enough)
PAGES = [
    {"name": "Dashboard", "nav": "Dashboard", "h1": "Bring lost things home."},
    {"name": "Report Lost Item", "nav": "Report Lost Item", "h1": "Report a Lost Item"},
    {"name": "Report Found Item", "nav": "Report Found Item", "h1": "Report a Found Item"},
    {"name": "Match Results", "nav": "Match Results", "h1": "Match Results"},
    {"name": "Smart Search", "nav": "Smart Search", "h1": "Smart Search"},
    {"name": "Manage Reports", "nav": "Manage Reports", "h1": "Manage Reports"},
    {"name": "Admin Dashboard", "nav": "Admin Dashboard", "h1": "Admin Dashboard"},
]

LCP_INIT_SCRIPT = """
window.__fm_lcp = [];
try {
  new PerformanceObserver(function (list) {
    for (const e of list.getEntries()) {
      window.__fm_lcp.push({ t: e.startTime, size: e.size, tag: e.element ? e.element.tagName : null });
    }
  }).observe({ type: "largest-contentful-paint", buffered: true });
} catch (err) {}
"""


def _copy_app(dest: Path) -> None:
    def ignore(directory, names):
        out = []
        for n in names:
            p = Path(directory) / n
            if n in {"__pycache__", ".pytest_cache", ".venv", ".git", "findmate.db"}:
                out.append(n)
            elif p.is_dir() and n == "uploads":
                out.append(n)
            elif n.startswith("secrets.toml") and not n.endswith(".example"):
                out.append(n)
        return out

    for item in COPY_ITEMS:
        src = ROOT / item
        if not src.exists():
            continue
        dst = dest / item
        if src.is_dir():
            shutil.copytree(src, dst, ignore=ignore)
        else:
            shutil.copy2(src, dst)
    (dest / "data").mkdir(exist_ok=True)
    (dest / "uploads").mkdir(exist_ok=True)


def _seed_fictional_samples(app_dir: Path, count: int = 10) -> int:
    """Insert the fictional sample reports WITHOUT embeddings (render-only dataset)."""
    code = (
        "import sys; sys.path.insert(0, '.');"
        "from datetime import date, timedelta;"
        "from database import db;"
        "from data.sample_data import SAMPLES;"
        "db.init_db();"
        "rows = SAMPLES[:%d];"
        "n = 0\n"
        "for i, (kind, name, desc, cat, loc, days, cname, email) in enumerate(rows):\n"
        "    db.add_item(kind, name, desc, cat, loc, str(date.today() - timedelta(days=days)), None, cname, email, None, contact_number='0300000%%04d' %% (i + 1)); n += 1\n"
        "print(n)"
    ) % count
    out = subprocess.run([sys.executable, "-c", code], cwd=str(app_dir), capture_output=True,
                         text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError("seeding sample data failed: " + out.stderr[-800:])
    return int(out.stdout.strip().splitlines()[-1])


def _wait_health(url: str, timeout: float = 90.0) -> None:
    health = url.rstrip("/") + "/_stcore/health"
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(health, timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.4)
    raise RuntimeError(f"Streamlit did not become healthy at {health}: {last}")


def _document_metrics(page) -> dict:
    return page.evaluate(
        """() => {
          const nav = performance.getEntriesByType('navigation')[0] || {};
          const paints = {};
          for (const e of performance.getEntriesByType('paint')) paints[e.name] = e.startTime;
          const lcp = window.__fm_lcp || [];
          const last = lcp.length ? lcp[lcp.length - 1] : null;
          return {
            ttfb_ms: nav.responseStart === undefined ? null : nav.responseStart,
            dom_content_loaded_ms: nav.domContentLoadedEventEnd === undefined ? null : nav.domContentLoadedEventEnd,
            load_event_ms: nav.loadEventEnd === undefined ? null : nav.loadEventEnd,
            first_paint_ms: paints['first-paint'] === undefined ? null : paints['first-paint'],
            fcp_ms: paints['first-contentful-paint'] === undefined ? null : paints['first-contentful-paint'],
            lcp_ms: last ? last.t : null,
            lcp_tag: last ? last.tag : null,
            lcp_entries: lcp.length,
          };
        }"""
    )


def _rounded_metrics(raw: dict, hero_ready_ms: float) -> dict:
    out = {"hero_ready_ms": round(hero_ready_ms, 1)}
    for key, value in raw.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = round(float(value), 1)
        else:
            out[key] = value
    return out


def _wait_h1(page, h1_text: str, timeout_ms: int = 60000) -> None:
    page.locator("h1").filter(has_text=h1_text).first.wait_for(state="visible", timeout=timeout_ms)


def _click_nav(page, nav_text: str) -> None:
    label = page.locator('[data-testid="stSidebar"] label').filter(has_text=nav_text).first
    label.click()


def _wait_settled(page, timeout_ms: int = 30000) -> bool:
    """Wait until Streamlit's running status widget is gone (page finished its rerun)."""
    try:
        page.wait_for_function(
            "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')",
            timeout=timeout_ms,
        )
        return True
    except Exception:
        return False


def run(args) -> dict:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        raise SystemExit("playwright is required for this measurement: pip install playwright (" + str(exc) + ")")

    import importlib.metadata as md
    try:
        pw_version = md.version("playwright")
    except Exception:
        pw_version = None

    tmp_dir = None
    server = None
    url = args.url
    dataset_size = 0
    dataset_note = "existing instance supplied with --url"
    try:
        if not url:
            tmp_dir = Path(tempfile.mkdtemp(prefix="findmate_browser_"))
            _copy_app(tmp_dir)
            if args.dataset == "sample":
                dataset_size = _seed_fictional_samples(tmp_dir)
                dataset_note = "fictional sample dataset inserted without embeddings (render-only)"
            else:
                dataset_note = "empty database (no reports)"
            port = args.port
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "utf-8"
            server = subprocess.Popen(
                [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless", "true",
                 "--server.address", "127.0.0.1", "--server.port", str(port),
                 "--browser.gatherUsageStats", "false"],
                cwd=str(tmp_dir), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            url = f"http://127.0.0.1:{port}"
            _wait_health(url)

        result: dict = {
            "what": "browser-level first screen: document FCP/LCP (Edge headless, local) and in-app page switch latency",
            "arguments": vars(args),
            "environment": environment_snapshot(),
            "dataset": {"size": dataset_size, "fictional": True, "note": dataset_note},
            "url": url,
            "viewport": VIEWPORT,
            "threshold_page_sec": PASS_PAGE_SECONDS,
        }

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=args.channel, headless=True, args=["--disable-gpu"])
            result["environment"].update({
                "browser": browser.version,
                "browser_channel": args.channel,
                "playwright": pw_version,
                "machine": platform.machine(),
            })

            # ---- 1. fresh document loads (cold browser profile first, then warm cache)
            loads = []
            for i in range(args.load_repeats):
                context = browser.new_context(viewport=VIEWPORT)
                context.add_init_script(LCP_INIT_SCRIPT)
                page = context.new_page()
                t0 = time.perf_counter()
                page.goto(url, wait_until="load", timeout=90000)
                _wait_h1(page, PAGES[0]["h1"], timeout_ms=90000)
                hero_ms = (time.perf_counter() - t0) * 1000.0
                _wait_settled(page)
                if i == 0:
                    result.setdefault("document_loads", {})["user_agent"] = page.evaluate("navigator.userAgent")
                page.wait_for_timeout(args.settle_ms)
                raw = _document_metrics(page)
                entry = _rounded_metrics(raw, hero_ms)
                entry["iteration"] = i + 1
                entry["kind"] = "cold_browser_profile" if i == 0 else "warm_browser_cache"
                loads.append(entry)
                page.close()
                context.close()
            result["document_loads"] = {
                "method": "new browser context per sample; goto(load) -> hero H1 visible; FCP/LCP after settle wait",
                "samples": loads,
                "cold_first": loads[0] if loads else None,
                "warm": loads[1:] if len(loads) > 1 else [],
                "settle_ms": args.settle_ms,
            }

            # ---- 2. in-app navigation between the seven pages (after the app has started)
            context = browser.new_context(viewport=VIEWPORT)
            page = context.new_page()
            page.goto(url, wait_until="load", timeout=90000)
            _wait_h1(page, PAGES[0]["h1"], timeout_ms=90000)
            _wait_settled(page)
            samples = {p["name"]: [] for p in PAGES}
            settled_samples = {p["name"]: [] for p in PAGES}
            current = 0
            order = list(range(len(PAGES)))
            for _ in range(args.rounds):
                for target in order:
                    if target == current:
                        continue  # clicking the current page is not a page switch
                    p = PAGES[target]
                    t0 = time.perf_counter()
                    _click_nav(page, p["nav"])
                    _wait_h1(page, p["h1"], timeout_ms=args.timeout_ms)
                    hero_ms = (time.perf_counter() - t0) * 1000.0
                    _wait_settled(page)
                    settled_ms = (time.perf_counter() - t0) * 1000.0
                    samples[p["name"]].append(hero_ms)
                    settled_samples[p["name"]].append(settled_ms)
                    current = target
            pages = []
            for p in PAGES:
                vals = samples[p["name"]]
                summary = {
                    "page": p["name"], "marker_h1": p["h1"], "runs": len(vals),
                    "samples_ms": [round(v, 1) for v in vals],
                    "min_ms": round(min(vals), 1) if vals else None,
                    "median_ms": round(statistics.median(vals), 1) if vals else None,
                    "max_ms": round(max(vals), 1) if vals else None,
                    "settled_median_ms": round(statistics.median(settled_samples[p["name"]]), 1) if vals else None,
                    "pass": bool(vals) and statistics.median(vals) <= PASS_PAGE_SECONDS * 1000.0,
                }
                pages.append(summary)
            result["page_first_screen_in_app"] = {
                "method": "already connected Streamlit session: click sidebar label -> that page's hero H1 visible; "
                          "settled = additionally Streamlit status widget gone",
                "what": "page first screen after the local app has started (the title/NFR-PERF-002 scenario)",
                "threshold_sec": PASS_PAGE_SECONDS,
                "rounds": args.rounds,
                "data_size": dataset_size,
                "pages": pages,
                "all_pages_pass": all(p["pass"] for p in pages),
            }
            context.close()
            browser.close()
        return result
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=15)
            except Exception:
                server.kill()
        if tmp_dir is not None:
            shutil.rmtree(tmp_dir, ignore_errors=True)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default=None, help="measure an already running local instance (default: start one)")
    parser.add_argument("--port", type=int, default=8531)
    parser.add_argument("--dataset", choices=["empty", "sample"], default="empty",
                        help="dataset for the self-started instance: empty (default) or 10 fictional samples")
    parser.add_argument("--channel", default="msedge", help="Playwright browser channel (default msedge)")
    parser.add_argument("--rounds", type=int, default=5, help="in-app navigation rounds over the seven pages")
    parser.add_argument("--load-repeats", type=int, default=3, help="fresh document loads")
    parser.add_argument("--settle-ms", type=int, default=800, help="wait before reading FCP/LCP")
    parser.add_argument("--timeout-ms", type=int, default=60000)
    parser.add_argument("--output", default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = run(args)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        out = Path(args.output)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
