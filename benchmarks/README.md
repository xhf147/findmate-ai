# Performance benchmarks

Reproducible measurements for the performance NFRs in the SRS:

- **NFR-PERF-001** — 1,000 reports: submit -> candidate list takes at most 3 s
  (the first model download/load is excluded).
- **NFR-PERF-002** — after the local app has started, the first screen of all
  seven pages renders in at most 2 s.
- **NFR-PERF-003** — smart search over 1,000 reports returns ranked results within 1 s.
- **NFR-PERF-004** — single instance supports 5,000 reports (assessment; no time threshold in the SRS).

Three scripts live here:

| Script | What it measures | Raw results |
|---|---|---|
| `benchmark_performance.py` | NFR-PERF-001 submit -> candidates, run_matching, AppTest page render (FM-TR-2026-002) | `results/perf_1000.json`, `results/perf_0_pages.json` |
| `benchmark_browser.py` | Browser-level first screen with Microsoft Edge: initial document FCP/LCP and in-app page switch latency for all seven pages | `results/browser_pages_empty.json` |
| `benchmark_scale_search.py` | NFR-PERF-003 smart search at 1,000 reports and the NFR-PERF-004 5,000-report scale assessment | `results/perf_scale_search.json` |

The full test design is in [`docs/performance-test-plan.md`](../docs/performance-test-plan.md);
the stage-2 measured results are in [`docs/performance-test-report.md`](../docs/performance-test-report.md);
the complete first-version test report (P0 acceptance, performance, scale, browser, known issues) is
[`docs/test-report.md`](../docs/test-report.md).

## What the script does

1. Generates deterministic, entirely fictional reports (12 item families, fixed seed)
   and writes them to a **temporary SQLite database** in one transaction —
   `data/findmate.db` and `uploads/` are never opened or modified.
2. By default uses a **controlled load** (`--embedding-mode controlled`): stored 384-d
   vectors are seeded random unit vectors, with `--planted-pairs` (default 200)
   deliberately similar lost/found pairs (cosine 0.50–0.90, same category/location).
   These vectors are for timing only and **cannot be used to judge match quality**.
3. Loads the embedding model once (not timed). `--embedding-mode text` instead embeds
   the generated descriptions with all-MiniLM-L6-v2 (useful for a text-density pre-trial).
4. Times `ai.matcher.run_matching()` repeatedly (cold first run recorded separately).
5. Times the whole submit path: new-report embedding -> `db.add_item` -> `run_matching`
   -> `db.list_matches(pending, 0.60)`.
6. Drives `app.py` with Streamlit `AppTest`: times one `at.run()` per page for all seven
   navigation entries, after a warm-up run, and records the markdown element count as
   a check that real content was rendered.
7. Writes a UTF-8 JSON report containing environment, dataset facts, every sample,
   median/p95/max, pass/fail per NFR and per-page element counts.

## Run

```powershell
# from the repository root, after installing requirements-dev.txt
.\.venv\Scripts\python.exe benchmarks\benchmark_performance.py `
  --size 1000 --repeats 5 --page-repeats 3 `
  --embedding-mode controlled --planted-pairs 200 `
  --output benchmarks\results\perf_1000.json
```

First-screen check on an empty database (the NFR-PERF-002 baseline):

```powershell
.\.venv\Scripts\python.exe benchmarks\benchmark_performance.py `
  --size 0 --page-repeats 3 --skip-submit --output benchmarks\results\perf_0_pages.json
```

Optional real-text pre-trial (density check — not the acceptance baseline):

```powershell
.\.venv\Scripts\python.exe benchmarks\benchmark_performance.py `
  --size 1000 --embedding-mode text --repeats 1 --skip-pages `
  --output benchmarks\results\perf_text_pretrial.json
```

Allow several minutes: dependency/model loading dominates the wall clock; the timed sections
themselves are short. The first run may download `all-MiniLM-L6-v2` (~90 MB) from Hugging Face
into the user's cache. On a restricted network set `HF_ENDPOINT`, `NO_PROXY` and
`HF_HUB_DISABLE_XET=1` as needed — environment setup only, not part of timing.

## Timing definitions (important)

- `matching.*`: `time.perf_counter()` around `run_matching()` only. The first call is
  recorded separately as `first_run_cold_cache_sec`; `samples_sec` are the following runs.
- `submit_to_candidates.*`: total from calling `embedding_for` for a new report to the
  return of the filtered candidate query. It includes one new-text embedding, SQLite insert,
  full matching and list retrieval; it excludes photo upload and form validation.
- `page_first_screen.*`: `time.perf_counter()` around `AppTest.run()` for each sidebar
  destination. `cold_first_run_sec` is the initial app run. AppTest measures the server-side
  script render, **not** browser paint (FCP/LCP); this proxy and its limits are stated in
  the test plan and test report.

## Browser-level first-screen benchmark (benchmark_browser.py)

`benchmark_browser.py` complements the AppTest proxy with a real browser. It needs the optional
`playwright` package and a locally installed Microsoft Edge (no Chromium download is required):

```powershell
.venv\Scripts\python.exe -m pip install playwright        # measurement-only, not in requirements*.txt
.venv\Scripts\python.exe benchmarks\benchmark_browser.py --dataset empty --rounds 5 --load-repeats 3 --output benchmarks\results\browser_pages_empty.json
```

What it does:

1. Copies the app source into a temporary directory, seeds an **empty** database (or `--dataset sample`
   for 10 fictional reports without embeddings) and starts its own Streamlit server on 127.0.0.1:8531.
   The real `data/findmate.db` and `uploads/` are never touched. With `--url` it measures an already running local instance instead.
2. Launches headless Edge (Playwright channel `msedge`, viewport 1440x900) and, for each of
   `--load-repeats` new browser contexts, records a fresh document load: TTFB, DOMContentLoaded, load,
   First Paint, **FCP** (`performance.getEntriesByType('paint')`), **LCP** (PerformanceObserver
   `largest-contentful-paint`, last entry after an 800 ms settle wait) and the time until the Dashboard hero H1 is visible.
   The first load uses the cold browser profile; the rest reuse the warm browser cache.
3. In one connected session, clicks each of the seven sidebar destinations for `--rounds` rounds and measures
   the time from the click until that page's hero H1 is visible. This is the browser-level counterpart of
   NFR-PERF-002 ("page first screen after the local app has started"). It also stores the time until the
   Streamlit status widget disappears ("settled"), which includes the full rerun.

Measured 2026-12-30 (Edge 159.0.4402.78, Windows 11, empty database):

- In-app page switch first screen: median **93.4-248.8 ms** per page, worst single 488.3 ms - all seven pages pass the 2 s threshold.
- Fresh document loads: hero H1 visible 4.11-5.25 s; FCP 0.38-4.13 s; LCP 4.13-4.92 s (first ever load: FCP 0.376 s, LCP 4.916 s, hero 5.248 s).
  The new-session bootstrap/TTFB (up to 3.8 s) dominates and is documented as a follow-up optimisation item in `docs/test-report.md`.

## Scale and smart-search benchmark (benchmark_scale_search.py)

```powershell
.venv\Scripts\python.exe benchmarks\benchmark_scale_search.py --sizes 1000 5000 --pages --page-repeats 1 --output benchmarks\results\perf_scale_search.json
```

It reuses the deterministic fictional generator and controlled vectors from `benchmark_performance.py`
(seed 20261217, 8 categories, 16 locations, 200 planted pairs). For each size it times:

- the full `run_matching()` (first cold-cache run recorded separately, then `--match-repeats` timed runs);
- the submit path: real-model `embedding_for(new report)` -> `db.add_item` -> `run_matching` -> `list_matches(pending, 0.60)`;
- smart search (`--search-repeats` natural-language queries): whole `ai.matcher.semantic_search(query)` call. NFR-PERF-003's 1 s threshold is judged at 1,000 reports; 5,000 reports is informational;
- with `--pages`: the seven pages under Streamlit `AppTest` at that size (server-side render, not browser paint).

Measured 2026-12-30:

| Metric (median) | 1,000 reports | 5,000 reports |
|---|---:|---:|
| Full `run_matching()` | 0.1316 s | 1.0279 s |
| Submit -> candidates | 0.1774 s | 1.1521 s |
| Smart search | 0.0439 s (max 0.0792 s, <=1 s PASS) | 0.1379 s (max 0.3235 s, reference) |
| Slowest of seven AppTest pages | 0.1564 s (Dashboard) | 0.6591 s (Dashboard) |

All timed runs completed without exceptions at both sizes. Controlled vectors are for timing only and cannot judge match quality.

Nothing in this directory is collected by `pytest` (file name is not `test_*.py`).
