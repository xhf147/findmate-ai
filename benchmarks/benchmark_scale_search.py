r"""Scale and smart-search benchmark for FindMate AI.

Covers the two SRS performance requirements that the stage-2 benchmark did not time:

* NFR-PERF-003 - smart search over 1,000 reports returns ranked results within 1 s
* NFR-PERF-004 - single instance supports 5,000 reports (assessment; no time threshold in SRS)

The load is the same deterministic fictional dataset and controlled-vector construction used by
benchmarks/benchmark_performance.py (seeded random unit vectors + planted pairs).  Controlled
vectors make timings reproducible; they are NOT model embeddings of the text and cannot be used
to judge match quality.  Every run uses a throw-away SQLite database, never data/findmate.db.

Usage (from the repository root, after installing requirements-dev.txt):

    .venv\Scripts\python.exe benchmarks\benchmark_scale_search.py --sizes 1000 5000 --output benchmarks\results\perf_scale_search.json
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
from benchmark_performance import (_controlled_vectors, _measure_pages, _seed_items,  # noqa: E402
                                   _summarize, environment_snapshot, synthesize_reports)

PASS_SEARCH_SECONDS = 1.0  # NFR-PERF-003
PASS_MATCH_SECONDS = 3.0   # NFR-PERF-001 reference
SEARCH_QUERIES = [
    "where is my black leather wallet with my bank cards",
    "I found a blue smartphone with a cracked screen",
    "lost a set of car keys with a red keychain",
    "student identity card in a blue holder",
    "something I can use to unlock my bike",
]


def _search_benchmark(db, matcher, size: int, repeats: int) -> dict:
    samples = []
    last_rows = None
    for i in range(repeats):
        query = SEARCH_QUERIES[i % len(SEARCH_QUERIES)]
        t0 = time.perf_counter()
        rows = matcher.semantic_search(query)
        samples.append(time.perf_counter() - t0)
        last_rows = rows
    summary = _summarize(samples)
    sims = [r["similarity"] for r in last_rows or []]
    summary.update({
        "what": "ai.matcher.semantic_search(query) over all open reports (embeds the query, ranks by cosine, top 20)",
        "queries": [SEARCH_QUERIES[i % len(SEARCH_QUERIES)] for i in range(repeats)],
        "top_k_returned_last": len(last_rows or []),
        "results_sorted_desc_last": sims == sorted(sims, reverse=True),
        "threshold_sec": PASS_SEARCH_SECONDS,
        "threshold_applies": size == 1000,
        "pass": statistics.median(samples) <= PASS_SEARCH_SECONDS if size == 1000 else None,
    })
    return summary


def run_size(size: int, args, matcher, db, embedder_mod) -> dict:
    from ai.matcher import embedding_for, run_matching
    from config import DEFAULT_THRESHOLD

    out: dict = {"size": size}
    with tempfile.TemporaryDirectory(prefix="findmate_scale_") as tmp:
        db.DATA_DIR = Path(tmp)
        db.DB_PATH = Path(tmp) / "benchmark.db"
        db.UPLOAD_DIR = Path(tmp) / "uploads"
        db.init_db()
        reports = synthesize_reports(size, args.seed)
        vectors, planted = _controlled_vectors(reports, args.planted_pairs, args.seed)
        _seed_items(db, reports, vectors)
        out["dataset"] = {
            "size": size,
            "lost": sum(1 for r in reports if r["kind"] == "lost"),
            "found": sum(1 for r in reports if r["kind"] == "found"),
            "seed": args.seed,
            "fictional": True,
            "embedding_mode": "controlled_unit_vectors",
            "planted_pairs": planted,
            "categories": sorted({r["category"] for r in reports}),
            "unique_locations": len({r["location"] for r in reports}),
            "db_bytes_after_seed": db.DB_PATH.stat().st_size,
        }

        # ---- full rematch (cold location cache followed by timed repeats)
        embedder_mod._cached_one.cache_clear()
        t0 = time.perf_counter()
        first_pairs = run_matching()
        out["matching"] = {
            "what": "ai.matcher.run_matching(): full re-score of all open lost x found pairs",
            "first_run_cold_cache_sec": round(time.perf_counter() - t0, 4),
            "pairs_stored_first_run": first_pairs,
        }
        match_samples, pair_counts = [], []
        for _ in range(args.match_repeats):
            t0 = time.perf_counter()
            pair_counts.append(run_matching())
            match_samples.append(time.perf_counter() - t0)
        out["matching"].update(_summarize(match_samples))
        out["matching"]["pairs_stored_per_run"] = pair_counts
        out["matching"]["threshold_sec"] = PASS_MATCH_SECONDS
        out["matching"]["pass_reference"] = statistics.median(match_samples) <= PASS_MATCH_SECONDS

        # ---- submit -> candidates (embedding + insert + full rematch + candidate query)
        totals, embeds, matches, fetches = [], [], [], []
        for i in range(args.submit_repeats):
            extra = synthesize_reports(1, args.seed, start=size + i)[0]
            t0 = time.perf_counter()
            vec = embedding_for(extra["name"], extra["description"], extra["category"])
            t_embed = time.perf_counter() - t0
            item_id = db.add_item(
                kind=extra["kind"], name=extra["name"], description=extra["description"],
                category=extra["category"], location=extra["location"], event_date=extra["event_date"],
                image_path=None, contact_name=extra["contact_name"], contact_email=extra["contact_email"],
                embedding=vec, contact_number=extra["contact_number"])
            t1 = time.perf_counter()
            run_matching()
            t2 = time.perf_counter()
            db.list_matches("pending", DEFAULT_THRESHOLD)
            t3 = time.perf_counter()
            totals.append(t3 - t0)
            embeds.append(t_embed)
            matches.append(t2 - t1)
            fetches.append(t3 - t2)
            db.delete_item(item_id)
        run_matching()  # restore the exact N-report state
        out["submit_to_candidates"] = {
            "what": "embedding_for(new report) -> db.add_item -> run_matching -> list_matches(pending, 0.60)",
            **_summarize(totals),
            "embedding_sec": _summarize(embeds),
            "run_matching_sec": _summarize(matches),
            "candidate_fetch_sec": _summarize(fetches),
            "threshold_sec": PASS_MATCH_SECONDS,
            "pass_reference": statistics.median(totals) <= PASS_MATCH_SECONDS,
        }

        # ---- smart search (NFR-PERF-003 judged at 1,000 reports; 5,000 is an assessment)
        out["smart_search"] = _search_benchmark(db, matcher, size, args.search_repeats)

        # ---- optional AppTest page render at this scale (server-side script render)
        if args.pages:
            try:
                page_result = _measure_pages(db, args.page_repeats, args.page_timeout)
                page_result["dataset_size"] = size
                page_result["note"] = ("server-side AppTest render (NOT browser paint); "
                                       "at 5,000 reports this is a scale assessment")
                out["page_first_screen"] = page_result
                out["stable_no_exceptions"] = not page_result["errors"]
            except Exception as exc:  # noqa: BLE001
                out["page_first_screen"] = {"error": repr(exc)}
                out["stable_no_exceptions"] = False
        else:
            out["page_first_screen"] = {"skipped": True}
        out["stable_no_exceptions"] = out.get("stable_no_exceptions", True)
        out["timed_runs_completed"] = True
    return out


def run(args) -> dict:
    from ai import embedder as embedder_mod
    from ai import matcher
    from database import db

    result: dict = {"arguments": vars(args), "environment": environment_snapshot()}
    t0 = time.perf_counter()
    embedder_mod.get_model()  # load once; excluded from timing
    result["model_load_sec_excluded"] = round(time.perf_counter() - t0, 4)
    result["results"] = [run_size(size, args, matcher, db, embedder_mod) for size in args.sizes]
    result["summary"] = {}
    for item in result["results"]:
        size = item["size"]
        result["summary"][str(size)] = {
            "matching_median_sec": item["matching"]["median_sec"],
            "submit_median_sec": item["submit_to_candidates"]["median_sec"],
            "smart_search_median_sec": item["smart_search"]["median_sec"],
            "smart_search_max_sec": item["smart_search"]["max_sec"],
            "smart_search_pass": item["smart_search"]["pass"],
            "timed_runs_completed": item["timed_runs_completed"],
        }
    r1000 = next((r for r in result["results"] if r["size"] == 1000), None)
    result["nfr_perf_003_pass"] = bool(r1000 and r1000["smart_search"]["pass"])
    r5000 = next((r for r in result["results"] if r["size"] == 5000), None)
    result["nfr_perf_004_5000_assessment"] = None if r5000 is None else {
        "completed": bool(r5000.get("timed_runs_completed")),
        "stable_no_exceptions": bool(r5000.get("stable_no_exceptions")),
        "matching_median_sec": r5000["matching"]["median_sec"],
        "submit_median_sec": r5000["submit_to_candidates"]["median_sec"],
        "smart_search_median_sec": r5000["smart_search"]["median_sec"],
        "threshold_note": "SRS NFR-PERF-004 states 5,000 reports supported on one instance without a time threshold",
    }
    return result


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1000, 5000])
    parser.add_argument("--seed", type=int, default=20261217)
    parser.add_argument("--planted-pairs", type=int, default=200)
    parser.add_argument("--match-repeats", type=int, default=3)
    parser.add_argument("--submit-repeats", type=int, default=3)
    parser.add_argument("--search-repeats", type=int, default=5)
    parser.add_argument("--pages", action="store_true", help="also time the seven pages with AppTest at each size")
    parser.add_argument("--page-repeats", type=int, default=1)
    parser.add_argument("--page-timeout", type=int, default=600)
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
