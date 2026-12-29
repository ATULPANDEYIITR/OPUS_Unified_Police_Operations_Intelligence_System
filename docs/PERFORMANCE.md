# SQLite pagination performance checks

The benchmark creates a temporary SQLite database, inserts synthetic incidents,
checks the query plan for the severity index, and measures first-page
severity-filtered pagination. The temporary database is deleted when the
command exits.

Run from the repository root:

    python scripts/benchmark_store.py --records 500 --iterations 40 --page-size 25

The output is machine-readable JSON containing the fixture size, median and
95th-percentile query latency, page size, and SQLite query-plan details. The
benchmark has no fixed latency threshold because timing depends on the host,
filesystem, Python build, and SQLite build. It fails when the query planner no
longer uses idx_incidents_severity_created.

Change the workload when measuring another local environment:

    python scripts/benchmark_store.py --records 5000 --iterations 100 --page-size 50

This is an opt-in local benchmark, not a production load test. It does not
connect to external systems, use actual incident records, evaluate human
operators, or model network traffic. Run on a development machine only.

The dispatch history API also uses `idx_dispatches_created` for unfiltered
chronological reads and `idx_dispatches_status_created` for lifecycle-status
filters. Automated query-plan tests verify both indexed read paths, and the
database maintenance check verifies that both dispatch pagination indexes
exist. Dispatch history uses bounded keyset pages rather than offset scans.

The automated store regression tests check that the incident and dispatch
pagination query plans reference their expected indexes. The test suite
validates index selection, while the benchmark provides repeatable local
latency samples.
