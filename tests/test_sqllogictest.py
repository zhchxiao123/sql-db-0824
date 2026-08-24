"""Tests for the sqllogictest parser + runner.

These pin acceptance points (a) and (b):
- (a) a minimal single-value SELECT case runs end-to-end through the driver and
  PASSes with byte-identical comparison against the sqlite3 reference;
- (b) ``python -m sqllogictest <corpus>`` is a launchable driver entry that
  returns exit code 0 only when every case passes.
"""

import subprocess
import sys
from pathlib import Path

import sqlite3

from sql_db_0824.driver import connect as engine_connect

from sqllogictest.parser import SQLLogicTestParser, QueryCase
from sqllogictest.runner import render_result_set, run_file, run_case

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_parser_reads_minimal_query_case() -> None:
    cases = SQLLogicTestParser(
        "# comment\nquery I\nSELECT 1\n----\n1"
    ).parse()
    assert len(cases) == 1
    q = cases[0]
    assert isinstance(q, QueryCase)
    assert q.sql == "SELECT 1"
    assert q.expected == ["1"]
    assert q.types == "I"


def test_render_is_byte_identical_to_sqlite3_reference() -> None:
    # Reference runtime (raw stdlib sqlite3 binding).
    conn = sqlite3.connect(":memory:")
    ref_rows = [tuple(r) for r in conn.execute("SELECT 1").fetchall()]
    conn.close()
    ref_out = render_result_set(["1"], ref_rows)
    assert ref_out == "1\n"

    eng = engine_connect()
    try:
        cur = eng.execute("SELECT 1")
        rows = [tuple(r) for r in cur.fetchall()]
        out = render_result_set(["1"], rows)
    finally:
        eng.close()
    # Engine bytes must match reference bytes exactly.
    assert out == ref_out == "1\n"


def test_run_file_on_committed_corpus_reports_pass() -> None:
    corpus = REPO_ROOT / "corpus" / "0001_select1.test"
    eng = engine_connect()
    try:
        results, passed, failed = run_file(eng, str(corpus))
    finally:
        eng.close()
    assert passed == 1
    assert failed == 0
    assert results and results[0][1] is True  # the case reported PASS


def test_cli_entry_exit_code_zero() -> None:
    # Acceptance (b): `python -m sqllogictest <corpus>` from repo root exits 0.
    proc = subprocess.run(
        [sys.executable, "-m", "sqllogictest", "corpus/0001_select1.test"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PASS" in proc.stdout