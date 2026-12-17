#!/usr/bin/env python3
"""Performance benchmark for FindMate AI (NFR-PERF-001 / NFR-PERF-002).

The benchmark is deliberately self-contained and always uses a temporary SQLite
database: it never opens data/findmate.db or touches uploads/.

* NFR-PERF-001: at 1,000 reports, submit -> candidate list must take <= 3 s,
  excluding the first model download/load.
* NFR-PERF-002: after the local app is started, every one of the seven pages
  must render its first screen in <= 2 s.

The default dataset is a *controlled load*: 1,000 fictional reports whose stored
384-d vectors are seeded random unit vectors, plus `--planted-pairs` (default
200) deliberately similar lost/found pairs (cosine 0.50-0.90, same category and
location). This keeps the candidate count stable so the timing measures the
matcher code rather than an accidental text-similarity distribution. The vectors
are for performance measurement only and must not be used to judge match
quality. `--embedding-mode text` uses real model embeddings instead.

Run from the repository root:
    python benchmarks/benchmark_performance.py --size 1000 --repeats 5 \
        --page-repeats 3 --output benchmarks/results/perf_1000.json
"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SEED = 20261217
PASS_MATCH_SECONDS = 3.0
PASS_PAGE_SECONDS = 2.0
DEFAULT_THRESHOLD = 0.60

# ---------------------------------------------------------------------------
# Synthetic *fictional* dataset. 12 item families x colours x marks gives enough
# distinct texts to fill 1,000 report rows without using any real personal data.
# ---------------------------------------------------------------------------
COLOURS = ["black", "navy blue", "dark grey", "brown", "cream", "red", "forest green",
           "white", "silver", "pink", "yellow", "purple"]
MARKS = ["with a small scratch on the corner", "with a faded sticker", "with a visible crease",
         "with a red zip pull", "with a cracked screen protector", "with a tiny star charm",
         "with a handwritten label", "with a worn strap", "with a new protective case",
         "with a small ink stain", "with a silver clip", "with a frayed edge"]
PLACES = ["Central Library", "Main Library reading hall", "Engineering Building lobby",
          "Science Faculty lecture hall", "Student canteen", "East Sports Field",
          "Student Activity Centre", "North Bus Station", "Dormitory 3 reception",
          "Teaching Building A", "Campus coffee shop", "Arts Centre", "Medical School",
          "Language Lab", "University Gate", "Bicycle parking lot"]

FAMILIES = [
    {"category": "Wallets & Bags",
     "lost_name": "{c} leather wallet", "found_name": "{c} leather billfold",
     "lost": "Slim {c} leather wallet with several bank cards, a student ID and some cash inside, {m}.",
     "found": "Found a {c} leather billfold holding credit cards and a university identity card, {m}."},
    {"category": "Electronics",
     "lost_name": "{c} smartphone in a clear case", "found_name": "{c} Apple mobile phone",
     "lost": "A {c} iPhone in a transparent case with a few saved photos, {m}.",
     "found": "Found a {c} Apple smartphone with a clear cover, saved photos and {m}."},
    {"category": "Keys",
     "lost_name": "Toyota car keys with a {c} keychain", "found_name": "Bunch of keys with a Toyota remote",
     "lost": "Toyota car key fob with a {c} leather keychain and two small house keys, {m}.",
     "found": "A bunch of keys with a Toyota remote and a {c} key tag, {m}."},
    {"category": "Wallets & Bags",
     "lost_name": "{c} Nike backpack", "found_name": "{c} Nike rucksack",
     "lost": "A {c} Nike backpack containing a laptop, notebooks, a water bottle and {m}.",
     "found": "Found a {c} Nike rucksack with textbooks, a notebook computer, a drink bottle and {m}."},
    {"category": "Clothing & Accessories",
     "lost_name": "{c} folding umbrella", "found_name": "{c} umbrella with a wooden handle",
     "lost": "A {c} folding umbrella with a wooden handle and a wrist strap, {m}.",
     "found": "Found a {c} umbrella with a curved wooden handle left near the entrance, {m}."},
    {"category": "Other",
     "lost_name": "{c} insulated water bottle", "found_name": "{c} steel drink bottle",
     "lost": "A {c} insulated water bottle with a sticker on the lid, {m}.",
     "found": "Found a {c} steel drink bottle with a straw lid and a sticker, {m}."},
    {"category": "Electronics",
     "lost_name": "{c} over-ear headphones", "found_name": "{c} wireless headset",
     "lost": "A {c} pair of over-ear headphones in a hard case with a charging cable, {m}.",
     "found": "Found a {c} wireless headset in a hard travel case with a cable, {m}."},
    {"category": "Clothing & Accessories",
     "lost_name": "{c} prescription glasses", "found_name": "{c} pair of spectacles",
     "lost": "A {c} pair of prescription glasses in a brown hard case, {m}.",
     "found": "Found a {c} pair of spectacles with a brown case and cleaning cloth, {m}."},
    {"category": "Books & Stationery",
     "lost_name": "{c} spiral notebook", "found_name": "{c} lecture notebook",
     "lost": "A {c} spiral notebook with handwritten lecture notes and a maths formula sheet, {m}.",
     "found": "Found a {c} lecture notebook containing handwritten notes and a formula sheet, {m}."},
    {"category": "Documents & Cards",
     "lost_name": "{c} student identity card", "found_name": "{c} campus card",
     "lost": "A {c} student identity card with the name and number partly covered, {m}.",
     "found": "Found a {c} campus card with a photo and a partly covered student number, {m}."},
    {"category": "Sports & Toys",
     "lost_name": "{c} mountain bicycle", "found_name": "{c} mountain bike",
     "lost": "A {c} mountain bicycle with a black saddle, a rear rack and a small lock, {m}.",
     "found": "Found a {c} mountain bike with a black saddle, rear carrier and cable lock, {m}."},
    {"category": "Electronics",
     "lost_name": "{c} tablet computer", "found_name": "{c} tablet in a silicone sleeve",
     "lost": "A {c} tablet computer in a silicone sleeve with a charging cable, {m}.",
     "found": "Found a {c} tablet in a soft silicone sleeve together with a charging cable, {m}."},
]


def _controlled_vectors(reports: list[dict], planted_pairs: int, seed: int):
    """Return controlled unit vectors for the load-test dataset.

    Non-planted vectors are independent random unit vectors in 384 dimensions
    (pairwise cosine is almost always far below the 0.30 semantic gate).
    ``planted_pairs`` lost/found pairs get an exact cosine in [0.50, 0.90] and
    the same category/location so the weighted-score branch is exercised.
    """
    import numpy as np

    rng = np.random.default_rng(seed)
    matrix = rng.standard_normal((len(reports), 384), dtype=np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    lost_idx = [i for i, r in enumerate(reports) if r["kind"] == "lost"]
    found_idx = [i for i, r in enumerate(reports) if r["kind"] == "found"]
    k = min(planted_pairs, len(lost_idx), len(found_idx))
    for j in range(k):
        li, fi = lost_idx[j], found_idx[j]
        u = matrix[li].copy()
        w = rng.standard_normal(384).astype(np.float32)
        w -= float(w.dot(u)) * u
        w /= np.linalg.norm(w)
        cos_value = float(rng.uniform(0.50, 0.90))
        matrix[fi] = cos_value * u + math.sqrt(max(0.0, 1.0 - cos_value ** 2)) * w
        reports[fi]["category"] = reports[li]["category"]
        reports[fi]["location"] = reports[li]["location"]
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix, k


def _seed_items(db, reports: list[dict], vectors) -> None:
    """Bulk-insert the benchmark rows in ONE transaction (setup is not timed)."""
    sql = """INSERT INTO items (kind, name, description, category, location, event_date,
             image_path, contact_name, contact_email, embedding, created_at, contact_number)
             VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"""
    with db.connect() as conn:
        for i, r in enumerate(reports):
            blob = db._to_blob(vectors[i]) if vectors is not None else None
            conn.execute(sql, (r["kind"], r["name"], r["description"], r["category"], r["location"],
                               str(r["event_date"]), None, r["contact_name"], r["contact_email"], blob,
                               db._now(), r["contact_number"]))


def synthesize_reports(count: int, seed: int = SEED, start: int = 0) -> list[dict]:
    """Return `count` deterministic fictional reports (alternating lost / found)."""
    rng = random.Random(seed)
    reports: list[dict] = []
    for i in range(start, start + count):
        family = FAMILIES[i % len(FAMILIES)]
        kind = "lost" if i % 2 == 0 else "found"
        colour = rng.choice(COLOURS)
        mark = rng.choice(MARKS)
        location = rng.choice(PLACES)
        name = family["lost_name" if kind == "lost" else "found_name"].format(c=colour.capitalize())
        description = family[kind].format(c=colour, m=mark)
        reports.append({
            "kind": kind,
            "name": name,
            "description": description,
            "category": family["category"],
            "location": location,
            "event_date": date(2026, 11, 1) + timedelta(days=i % 28),
            "contact_name": f"Benchmark User {i}",
            "contact_email": f"bench{i}@example.com",
            "contact_number": f"03{i:09d}",
        })
    return reports


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _summarize(samples: list[float]) -> dict:
    ordered = sorted(samples)
    p95_index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "runs": len(samples),
        "samples_sec": [round(x, 4) for x in samples],
        "min_sec": round(ordered[0], 4),
        "median_sec": round(statistics.median(ordered), 4),
        "p95_sec": round(ordered[p95_index], 4),
        "max_sec": round(ordered[-1], 4),
    }


def _memory_gb() -> float | None:
    """Physical RAM in GB (best effort, Windows + POSIX)."""
    try:
        if platform.system() == "Windows":
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return round(stat.ullTotalPhys / 1024 ** 3, 1)
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3, 1)
    except Exception:
        return None


def _cpu_name() -> str | None:
    if platform.system() == "Windows":
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command",
                 "(Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)"],
                text=True, timeout=20, stderr=subprocess.DEVNULL)
            return out.strip() or None
        except Exception:
            return None
    try:
        with open("/proc/cpuinfo", encoding="utf8", errors="ignore") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return None


def environment_snapshot() -> dict:
    """Versions and machine facts required by SRS 9.1."""
    import importlib.metadata as md

    packages = {}
    for name in ("streamlit", "sentence-transformers", "torch", "scikit-learn", "numpy",
                 "pandas", "Pillow", "pytest"):
        try:
            packages[name] = md.version(name)
        except md.PackageNotFoundError:
            packages[name] = None
    return {
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "os": platform.platform(),
        "system": platform.system(),
        "python": platform.python_version(),
        "cpu": _cpu_name() or platform.processor() or "unknown",
        "cpu_count_logical": os.cpu_count(),
        "ram_gb": _memory_gb(),
        "packages": packages,
    }


# ---------------------------------------------------------------------------
# Benchmarks
# ---------------------------------------------------------------------------
def _measure_pages(db, page_repeats: int, timeout: int) -> dict:
    """Time one AppTest run per page (server-side script render, no browser paint)."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=timeout)
    t0 = time.perf_counter()
    at.run()
    cold_first_run = time.perf_counter() - t0
    if at.exception:
        raise RuntimeError(f"app.py raised during the initial run: {list(at.exception)}")
    options = list(at.sidebar.radio[0].options)
    samples: list[list[float]] = [[] for _ in options]
    element_counts: list[list[int]] = [[] for _ in options]
    errors: list[str] = []
    for _ in range(page_repeats):
        for index, option in enumerate(options):
            at.sidebar.radio[0].set_value(option)
            t0 = time.perf_counter()
            at.run()
            samples[index].append(time.perf_counter() - t0)
            if at.exception:
                errors.append(f"{option}: {list(at.exception)}")
                at.exception.clear()
            else:
                element_counts[index].append(len(at.markdown))
    pages = []
    for option, values, counts in zip(options, samples, element_counts):
        summary = _summarize(values)
        summary["page"] = option
        summary["markdown_elements_last"] = counts[-1] if counts else 0
        summary["pass"] = (not errors) and summary["median_sec"] <= PASS_PAGE_SECONDS
        pages.append(summary)
    return {
        "method": "streamlit.testing.v1.AppTest, server-side script render (no browser paint)",
        "threshold_sec": PASS_PAGE_SECONDS,
        "page_repeats": page_repeats,
        "cold_first_run_sec": round(cold_first_run, 4),
        "errors": errors,
        "pages": pages,
        "all_pages_pass": (not errors) and all(p["pass"] for p in pages),
    }


def run_benchmark(args) -> dict:
    from ai import embedder as embedder_mod
    from ai.matcher import embedding_for, ensure_embeddings, run_matching
    from database import db

    result: dict = {"arguments": vars(args), "environment": environment_snapshot()}
    with tempfile.TemporaryDirectory(prefix="findmate_perf_") as tmp:
        # Redirect all persistence to a throw-away directory BEFORE any DB call.
        db.DATA_DIR = Path(tmp)
        db.DB_PATH = Path(tmp) / "benchmark.db"
        db.UPLOAD_DIR = Path(tmp) / "uploads"
        db.init_db()
        result["dataset"] = {"size": args.size, "seed": args.seed}

        if args.size > 0:
            reports = synthesize_reports(args.size, args.seed)
            vectors = None
            planted = 0
            if args.embedding_mode == "controlled":
                vectors, planted = _controlled_vectors(reports, args.planted_pairs, args.seed)
            _seed_items(db, reports, vectors)
            result["dataset"].update({
                "lost": sum(1 for r in reports if r["kind"] == "lost"),
                "found": sum(1 for r in reports if r["kind"] == "found"),
                "categories": sorted({r["category"] for r in reports}),
                "unique_locations": len({r["location"] for r in reports}),
                "fictional": True,
                "embedding_mode": args.embedding_mode,
                "planted_pairs": planted if args.embedding_mode == "controlled" else None,
            })

            t0 = time.perf_counter()
            embedder_mod.get_model()  # load once; explicitly excluded from timing
            result["model_load_sec_excluded"] = round(time.perf_counter() - t0, 4)

            if args.embedding_mode == "text":
                t0 = time.perf_counter()
                ensure_embeddings(db.list_items())
                result["dataset"]["embedding_build_sec_excluded"] = round(time.perf_counter() - t0, 4)
            else:
                # Vectors were stored with the rows; no text embedding is built for the load.
                result["dataset"]["embedding_build_sec_excluded"] = 0.0

            # Cold-cache first full rematch (location embeddings are not cached yet).
            embedder_mod._cached_one.cache_clear()
            t0 = time.perf_counter()
            first_pairs = run_matching()
            result["matching"] = {
                "what": "ai.matcher.run_matching(): full re-score of all open lost x found pairs",
                "first_run_cold_cache_sec": round(time.perf_counter() - t0, 4),
                "pairs_stored_first_run": first_pairs,
            }

            match_samples: list[float] = []
            stored_counts: list[int] = []
            for _ in range(args.repeats):
                t0 = time.perf_counter()
                stored_counts.append(run_matching())
                match_samples.append(time.perf_counter() - t0)
            result["matching"].update(_summarize(match_samples))
            result["matching"]["pairs_stored_per_run"] = stored_counts
            result["matching"]["threshold_sec"] = PASS_MATCH_SECONDS
            result["matching"]["pass"] = statistics.median(match_samples) <= PASS_MATCH_SECONDS

            if args.skip_submit:
                result["submit_to_candidates"] = {"skipped": True}
            else:
                totals, embeds, matches, fetches = [], [], [], []
                for i in range(args.repeats):
                    extra = synthesize_reports(1, args.seed, start=args.size + i)[0]
                    t0 = time.perf_counter()
                    vec = embedding_for(extra["name"], extra["description"], extra["category"])
                    t_embed = time.perf_counter() - t0
                    item_id = db.add_item(
                        kind=extra["kind"], name=extra["name"], description=extra["description"],
                        category=extra["category"], location=extra["location"], event_date=extra["event_date"],
                        image_path=None, contact_name=extra["contact_name"], contact_email=extra["contact_email"],
                        embedding=vec, contact_number=extra["contact_number"])
                    t1 = time.perf_counter()
                    n_pairs = run_matching()
                    t2 = time.perf_counter()
                    candidates = db.list_matches("pending", DEFAULT_THRESHOLD)
                    t3 = time.perf_counter()
                    totals.append(t3 - t0)
                    embeds.append(t_embed)
                    matches.append(t2 - t1)
                    fetches.append(t3 - t2)
                    db.delete_item(item_id)  # back to exactly args.size reports for the next run
                result["submit_to_candidates"] = {
                    "what": "embedding_for(new report) -> db.add_item -> run_matching -> list_matches(pending, 0.60)",
                    **_summarize(totals),
                    "embedding_sec": _summarize(embeds),
                    "run_matching_sec": _summarize(matches),
                    "candidate_fetch_sec": _summarize(fetches),
                    "threshold_sec": PASS_MATCH_SECONDS,
                    "pass": statistics.median(totals) <= PASS_MATCH_SECONDS,
                }
                # Run once more after the last deletion so page timings see the N-report state.
                run_matching()

        if args.skip_pages:
            result["page_first_screen"] = {"skipped": True}
        else:
            result["page_first_screen"] = _measure_pages(db, args.page_repeats, args.timeout)
            result["page_first_screen"]["dataset_size"] = args.size

    return result


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--size", type=int, default=1000, help="number of fictional reports to load")
    parser.add_argument("--repeats", type=int, default=5, help="timed repetitions for matching / submit")
    parser.add_argument("--page-repeats", type=int, default=3, help="timed repetitions for each page")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--embedding-mode", choices=["controlled", "text"], default="controlled",
                        help="controlled = seeded random unit vectors plus planted pairs (default); "
                             "text = real all-MiniLM-L6-v2 embeddings of the generated descriptions")
    parser.add_argument("--planted-pairs", type=int, default=200,
                        help="number of deliberately similar lost/found pairs in controlled mode")
    parser.add_argument("--timeout", type=int, default=300, help="AppTest timeout per run (seconds)")
    parser.add_argument("--skip-submit", action="store_true")
    parser.add_argument("--skip-pages", action="store_true")
    parser.add_argument("--output", type=str, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = run_benchmark(args)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    # Write the UTF-8 result first: a Windows console may be GBK and cannot encode page-name emoji.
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
