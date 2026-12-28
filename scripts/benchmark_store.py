"""Opt-in synthetic-data benchmark for OPUS incident keyset pagination."""

from __future__ import annotations

import argparse
import json
import statistics
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from opus.store import OPUSStore  # noqa: E402

SEVERITIES = ("low", "medium", "high", "critical")


def percentile(values: list[float], percentile_value: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int((len(ordered) * percentile_value + 0.999999)) - 1))
    return ordered[index]


def run_benchmark(records: int, iterations: int, page_size: int) -> dict[str, object]:
    """Populate a temporary database and measure a filtered first-page query."""
    with tempfile.TemporaryDirectory(prefix="opus-benchmark-") as directory:
        database = Path(directory) / "benchmark.sqlite3"
        store = OPUSStore(database)
        store.initialize()

        for index in range(records):
            store.create_incident(
                kind=f"Synthetic benchmark event {index:06d}",
                severity=SEVERITIES[index % len(SEVERITIES)],
                description="Generated performance fixture. No real-world data.",
                location="SYNTHETIC-BENCHMARK",
            )

        with sqlite3.connect(database) as connection:
            plan_rows = connection.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM incidents "
                "WHERE severity = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                ("high", page_size + 1),
            ).fetchall()
        query_plan = [str(row[3]) for row in plan_rows]
        index_used = any("idx_incidents_severity_created" in detail for detail in query_plan)
        if not index_used:
            raise RuntimeError("Severity pagination query did not use its expected SQLite index.")

        # One warm-up query is excluded from the reported sample.
        warmup = store.list_incidents_page(severity="high", limit=page_size)
        if not isinstance(warmup.get("items"), list):
            raise RuntimeError("Pagination returned an invalid result shape.")

        durations_ms: list[float] = []
        for _ in range(iterations):
            started = time.perf_counter()
            page = store.list_incidents_page(severity="high", limit=page_size)
            durations_ms.append((time.perf_counter() - started) * 1000)
            if len(page["items"]) > page_size:
                raise RuntimeError("Pagination exceeded the requested page size.")

        return {
            "ok": True,
            "database_records": records,
            "filter": {"severity": "high"},
            "page_size": page_size,
            "iterations": iterations,
            "median_ms": round(statistics.median(durations_ms), 4),
            "p95_ms": round(percentile(durations_ms, 0.95), 4),
            "query_plan": query_plan,
            "expected_index_used": index_used,
            "fixture_data": "synthetic-only",
            "database_lifetime": "temporary; removed after benchmark",
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Benchmark OPUS SQLite incident pagination with synthetic records."
    )
    parser.add_argument("--records", type=int, default=500, help="Number of synthetic incidents (1-10000).")
    parser.add_argument("--iterations", type=int, default=40, help="Measured query iterations (1-1000).")
    parser.add_argument("--page-size", type=int, default=25, help="Requested page size (1-100).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not 1 <= args.records <= 10000:
        print(json.dumps({"ok": False, "error": "records must be between 1 and 10000."}), file=sys.stderr)
        return 2
    if not 1 <= args.iterations <= 1000:
        print(json.dumps({"ok": False, "error": "iterations must be between 1 and 1000."}), file=sys.stderr)
        return 2
    if not 1 <= args.page_size <= 100:
        print(json.dumps({"ok": False, "error": "page-size must be between 1 and 100."}), file=sys.stderr)
        return 2
    try:
        result = run_benchmark(args.records, args.iterations, args.page_size)
    except (OSError, sqlite3.DatabaseError, RuntimeError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
