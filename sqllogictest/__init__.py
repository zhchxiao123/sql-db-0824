"""sqllogictest runner for the sql-db-0824 engine.

Parses sqllogictest corpus files (``.test``), executes each case against the
engine via its DB-API 2.0 driver, renders the result set, and reports
PASS/FAIL per case.  See :mod:`sqllogictest.runner` for the CLI entry.
"""

from .parser import SQLLogicTestParser, Case, StatementCase, QueryCase
from .runner import run_case, run_file, render_result_set

__all__ = [
    "SQLLogicTestParser",
    "Case",
    "StatementCase",
    "QueryCase",
    "run_case",
    "run_file",
    "render_result_set",
]