# Performance benchmarks

Reproducible measurements for the two performance NFRs in the SRS:

- **NFR-PERF-001** — 1,000 reports: submit -> candidate list takes at most 3 s
  (the first model download/load is excluded).
- **NFR-PERF-002** — after the local app has started, the first screen of all
  seven pages renders in at most 2 s.

The full test design is in [`docs/performance-test-plan.md`](../docs/performance-test-plan.md);
the measured results are in [`docs/performance-test-report.md`](../docs/performance-test-report.md).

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

Nothing in this directory is collected by `pytest` (file name is not `test_*.py`).
