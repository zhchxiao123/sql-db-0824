"""Deterministic performance-baseline capture for sql-db-0824.

This is acceptance point (c): the benchmark script the repository ships.  It
executes a representative read/write load against the engine (through the
driver) and against the raw ``sqlite3`` reference runtime, measures the same
metrics on both, and writes the committed reference file ``baseline.json``.

Methodology is committed in docs/architecture.md §\"performance benchmark
methodology\" — this script implements it verbatim so the baseline is
reproducible from a clean checkout.

- Load.  ``LOAD`` fixed row count written into a single table, then four
  representative operations: ``insert`` (bulk write of the load), ``scan``
  (SELECT * over all rows), ``agg`` (SELECT COUNT/SUM/AVG), ``point``
  (primary-key equality lookup).
- Metrics.  Wall-clock seconds per operation (best-of-ROUNDS); rows/sec is a
  derived measure for the bulk operations.
- Comparison baseline.  Each operation runs on the engine driver and on the
  raw ``sqlite3`` reference (the same SQLite runtime the engine delegates
  to); both are recorded so later slices can keep the \"equivalent or better\"
  band honest.  This slice records the baseline only; hitting a target band
  is out of this slice's scope (see docs/architecture.md).
"""

import json
import os
import time
from typing import Any, Callable, Dict, List, Sequence

import sqlite3

from sql_db_0824.driver import connect as engine_connect

OUT_PATH = os.path.join(os.path.dirname(__file__), "baseline.json")

LOAD = 100_000  # rows written during a benchmark run
ROUNDS = 3      # best-of-N per operation


def _measure(fn: Callable[[], Any]) -> float:
    """Best-of-``ROUNDS`` wall-clock seconds for ``fn``."""
    best = float("inf")
    for _ in range(ROUNDS):
        start = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - start)
    return best


def _sample_rows() -> List[tuple]:
    """Deterministic load rows — no PRNG/current-time dependency, so a rerun
    reproduces the same load and the baseline is comparable across runs."""
    return [(i, "name-%06d" % i, i * 0.5) for i in range(1, LOAD + 1)]


def setup(conn) -> None:
    conn.execute("DROP TABLE IF EXISTS t")
    conn.execute("CREATE TABLE t (a INTEGER PRIMARY KEY, b TEXT, c REAL)")


def operations(conn) -> Dict[str, float]:
    """Measure four representative operations on a fresh ``t`` table."""
    res: Dict[str, float] = {}

    def _insert():
        setup(conn)
        conn.executemany("INSERT INTO t (a, b, c) VALUES (?,?,?)", _sample_rows())

    res["insert"] = _measure(_insert)

    def _scan():
        conn.execute("SELECT * FROM t").fetchall()

    res["scan"] = _measure(_scan)

    def _agg():
        conn.execute("SELECT COUNT(*), SUM(c), AVG(c) FROM t").fetchone()

    res["agg"] = _measure(_agg)

    def _point():
        conn.execute("SELECT b FROM t WHERE a = ?", (LOAD // 2,)).fetchone()

    res["point"] = _measure(_point)
    return res


def main(argv=None) -> int:
    eng = engine_connect()
    try:
        engine_secs = operations(eng.conn)
    finally:
        eng.close()

    ref_conn = sqlite3.connect(":memory:")
    try:
        ref_secs = operations(ref_conn)
    finally:
        ref_conn.close()

    def rows_per_sec(secs: Dict[str, float]) -> Dict[str, float]:
        return {k: LOAD / v for k, v in secs.items() if v > 0}

    baseline = {
        "schema": "sql-db-0824.baseline/v1",
        "load": {
            "row_count": LOAD,
            "table": "t(a INTEGER PRIMARY KEY, b TEXT, c REAL)",
            "rounds_best_of": ROUNDS,
        },
        "metrics": {
            "wall_seconds": {
                "engine": engine_secs,
                "sqlite3_reference": ref_secs,
            },
            "rows_per_second": {
                "engine": rows_per_sec(engine_secs),
                "sqlite3_reference": rows_per_sec(ref_secs),
            },
        },
        "comparison_note": (
            "Baseline only in this slice. Later slices run the same load and "
            "must stay within an 'equivalent or better' band vs sqlite3_reference."
        ),
        "engine": {"backend": "python stdlib sqlite3", "runtime": sqlite3.sqlite_version},
        "reference": {"runtime": sqlite3.sqlite_version},
    }
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(baseline, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("baseline written to %s" % OUT_PATH)
    print(json.dumps(baseline["metrics"]["wall_seconds"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())