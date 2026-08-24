"""sqllogictest runner: execute cases against the sql-db-0824 engine and
compare result sets byte-for-byte with a sqlite3 reference.

The runner is the acceptance point pinned by the task contract:

- (a) an end-to-end path — a corpus case's SQL is executed against the engine
      (through ``sql_db_0824.driver.connect``) and the rendered result set is
      compared byte-for-byte with the sqlite3 reference output (also executed
      through the stdlib ``sqlite3`` binding, which is the same reference SQLite
      runtime the engine delegates to).  A case reports PASS (or FAIL with the
      offending diff).
- (b) the runner entry is a documented, repository-root launchable command
      (see ``sqllogictest/__main__.py``): ``python -m sqllogictest corpus/``.

Rendering contract (committed in docs/architecture.md): result values are
formatted the way sqlite3's ``sqlite3`` mode prints them — one row per line,
columns tab-separated, ``NULL`` cells rendered as ``NULL``.
"""

import csv
import io
import os
import sys
from typing import Any, Iterable, List, Optional, Sequence, Tuple

from sql_db_0824.driver import connect

from .parser import Case, QueryCase, StatementCase

# Row/column rendering used both for the engine output and the reference
# output, so that the byte-identity comparison is between identical renderers.
_CSV = csv.writer  # (unused alias guard; real writer built per call)


def render_result_set(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    """Render a result set as byte-identical sqlite3-style output.

    One row per line; columns tab-separated; ``None`` cells render as ``NULL``;
    a trailing newline terminates the block.  This is the exact byte contract
    asserted by the runner on both engine and reference output.
    """
    out = io.StringIO()
    for row in rows:
        out.write("\t".join(_render_cell(c) for c in row))
        out.write("\n")
    return out.getvalue()


def _render_cell(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, float):
        return _format_float(value)
    if isinstance(value, str):
        return value
    return str(value)


def _format_float(value: float) -> str:
    # Match sqlite3's text representation closely enough for the pinned corpus:
    # integral floats print as N.0 (sqlite3 prints 1.0 not 1), non-integral
    # floats print with repr-style shortest form.  Both engine and reference go
    # through the *same* renderer, so the asserted bytes stay deterministic.
    if value.is_integer():
        return "%.1f" % value
    return repr(value)


def run_case(engine, case: Case) -> Tuple[bool, str]:
    """Execute ``case`` against ``engine``; return ``(passed, detail)``.

    For statement cases the check is success/expected-error.  For query cases
    the engine output must equal the reference output *byte for byte*, and the
    reference is produced by executing the same SQL through the stdlib sqlite3
    binding (reference runtime).  The expected block in the corpus file is also
    checked so drift between the committed corpus and the reference is caught.
    """
    if isinstance(case, StatementCase):
        return _run_statement(engine, case)
    if isinstance(case, QueryCase):
        return _run_query(engine, case)
    return False, "unknown case type %r" % type(case).__name__


def _run_statement(engine, case: StatementCase) -> Tuple[bool, str]:
    try:
        engine.execute(case.sql)
        ok = not case.expect_error
        detail = "statement executed" if ok else "expected error but statement succeeded"
    except Exception as exc:  # any driver/engine error counts as failure
        if case.expect_error:
            return True, "statement error as expected: %s" % (exc,)
        return False, "statement failed unexpectedly: %s" % (exc,)
    return ok, detail


def _run_query(engine, case: QueryCase) -> Tuple[bool, str]:
    # Engine side: run through the driver and render.
    try:
        cur = engine.execute(case.sql)
        headers = [d[0] for d in cur.description] or []
        rows = [tuple(r) for r in cur.fetchall()]
    except Exception as exc:
        return False, "query raised %s: %s" % (type(exc).__name__, exc)
    engine_out = render_result_set(headers, rows)

    # Reference side: same SQL through the stdlib sqlite3 binding.
    import sqlite3

    ref_conn = sqlite3.connect(":memory:")
    try:
        ref_cur = ref_conn.execute(case.sql)
        ref_headers = [d[0] for d in ref_cur.description] or []
        ref_rows = [tuple(r) for r in ref_cur.fetchall()]
    except Exception as exc:
        ref_conn.close()
        return False, "reference query raised %s: %s" % (type(exc).__name__, exc)
    ref_out = render_result_set(ref_headers, ref_rows)
    ref_conn.close()

    # Byte-identical comparison with the reference.
    if engine_out != ref_out:
        return False, _diff(engine_out, ref_out, "engine output", "sqlite3 reference")

    # The committed expected block must match the reference byte-for-byte too.
    expected = "\n".join(case.expected) + ("\n" if case.expected else "")
    if ref_out != expected:
        return False, _diff(ref_out, expected, "sqlite3 reference", "corpus expected block")
    return True, "%d row(s) matched reference byte-for-byte" % len(rows)


def _diff(actual: str, expected: str, actual_name: str, expected_name: str) -> str:
    al = actual.splitlines()
    el = expected.splitlines()
    detail = "%s != %s (byte comparison failed)" % (actual_name, expected_name)
    for idx, (a, e) in enumerate(zip(al, el)):
        if a != e:
            detail += "\n  first diff at line %d:\n    %s: %r\n    %s: %r" % (idx + 1, actual_name, a, expected_name, e)
            return detail
    detail += "\n  length differs: %d vs %d lines" % (len(al), len(el))
    return detail


def _walk_corpus(root: str) -> List[str]:
    files: List[str] = []
    if os.path.isfile(root):
        return [root]
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in sorted(filenames):
            if fn.endswith(".test"):
                files.append(os.path.join(dirpath, fn))
    return sorted(files)


def run_file(engine, path: str) -> Tuple[List[Tuple[str, bool, str]], int, int]:
    """Run every case in ``path``; return ``(results, passed, failed)``."""
    from .parser import SQLLogicTestParser

    with open(path, "r", encoding="utf-8") as fh:
        cases = SQLLogicTestParser(fh.read(), source=path).parse()
    results: List[Tuple[str, bool, str]] = []
    passed = 0
    failed = 0
    for idx, case in enumerate(cases, 1):
        ok, detail = run_case(engine, case)
        name = "query" if isinstance(case, QueryCase) else "statement"
        if ok:
            passed += 1
        else:
            failed += 1
        results.append(("%s:%d %s" % (path, case.linenum, name), ok, detail))
    return results, passed, failed


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry: ``python -m sqllogictest <corpus-file-or-dir>``."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 1:
        sys.stderr.write("usage: python -m sqllogictest <corpus-file-or-dir> ...\n")
        return 2
    engine = connect()
    total_passed = 0
    total_failed = 0
    for target in argv:
        for path in _walk_corpus(target):
            results, passed, failed = run_file(engine, path)
            total_passed += passed
            total_failed += failed
            for name, ok, detail in results:
                print("%-60s %s" % (name, "PASS" if ok else "FAIL"))
                if not ok:
                    print("      " + detail.replace("\n", "\n      "))
            print("%s: %d passed, %d failed" % (path, passed, failed))
    print("TOTAL: %d passed, %d failed" % (total_passed, total_failed))
    engine.close()
    return 1 if total_failed else 0