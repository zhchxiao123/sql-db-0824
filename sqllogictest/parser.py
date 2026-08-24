"""Token parser for the standard sqllogictest corpus format.

Implements the corpus dialect pinned in docs/architecture.md — the format used
by SQLite's sqllogictest test suite.  A corpus file is a sequence of records:

- ``statement ok <sql>`` — the statement must execute without error.
- ``statement error <sql>`` — the statement must fail.
- ``query <types> [<sort-mode>] [<label>]`` — a query case.  The SQL text
  follows on the next lines until a ``----`` separator; the lines after that
  are the expected result block (tab-separated cells, one row per line).  A
  blank line at the end of the result block terminates the record.

``<types>`` is a per-column type descriptor from sqllogictest: ``I`` integer,
``R`` floating point, ``T`` text.  ``<sort-mode>`` is ``nosort`` (default),
``valuesort`` or ``rowsort``; ``<label>`` is an optional human-readable name.
Lines starting with ``#`` are comments.
"""

from dataclasses import dataclass, field
from typing import List


@dataclass
class Case:
    """Base class for a parsed sqllogictest case."""

    linenum: int


@dataclass
class StatementCase(Case):
    """A ``statement ok`` / ``statement error`` case."""

    expect_error: bool
    sql: str


@dataclass
class QueryCase(Case):
    """A ``query`` case with a type descriptor and expected result block.

    ``expected`` is the list of result lines captured verbatim from the file
    (used for byte-identical comparison).  ``types`` is the sqllogictest type
    descriptor; ``sort_mode`` is ``nosort``/``valuesort``/``rowsort`` (default
    ``nosort``, the exact-order contract that the committed corpus relies on).
    """

    types: str
    sort_mode: str
    label: str
    sql: str
    expected: List[str] = field(default_factory=list)


class SQLLogicTestParser:
    """Parse a sqllogictest file into an ordered list of cases."""

    def __init__(self, text: str, source: str = "<string>") -> None:
        self._lines = text.splitlines()
        self._source = source

    def parse(self) -> List[Case]:
        cases: List[Case] = []
        i = 0
        n = len(self._lines)
        while i < n:
            line = self._lines[i].strip()
            if not line or line.startswith("#"):
                i += 1
                continue
            if line.startswith("query"):
                i = self._parse_query(cases, i)
                continue
            if line.startswith("statement"):
                i = self._parse_statement(cases, i)
                continue
            raise ValueError(
                "%s:%d: unrecognized sqllogictest directive: %r"
                % (self._source, i + 1, line)
            )
        return cases

    def _parse_statement(self, cases: List[Case], i: int) -> int:
        linenum = i + 1
        line = self._lines[i].strip()
        # split(None, 1) with a space+newline distinction: use a manual split so
        # we can pull the exact "ok"/"error" trailing token out of "statement X".
        toks = line.split(None, 2)
        directive = toks[0]
        outcome = toks[1] if len(toks) > 1 else ""
        if directive != "statement" or outcome not in ("ok", "error"):
            raise ValueError("%s:%d: bad statement directive %r" % (self._source, linenum, line))
        expect_error = outcome == "error"
        sql_parts: List[str] = []
        if len(toks) > 2:
            sql_parts.append(toks[2])
        i += 1
        while i < len(self._lines) and self._lines[i].strip():
            sql_parts.append(self._lines[i].strip())
            i += 1
        cases.append(
            StatementCase(linenum=linenum, expect_error=expect_error, sql=" ".join(sql_parts))
        )
        return i

    def _parse_query(self, cases: List[Case], i: int) -> int:
        linenum = i + 1
        header = self._lines[i].strip()
        toks = header.split()
        if len(toks) < 2:
            raise ValueError("%s:%d: query directive needs a type string" % (self._source, linenum))
        types = toks[1]
        sort_mode = "nosort"
        label = ""
        if len(toks) > 2 and toks[2] in ("nosort", "valuesort", "rowsort", "hash"):
            sort_mode = toks[2]
            label = toks[3] if len(toks) > 3 else ""
        elif len(toks) > 2:
            label = " ".join(toks[2:])
        i += 1
        sql_parts: List[str] = []
        while i < len(self._lines) and self._lines[i].strip() != "----":
            sql_parts.append(self._lines[i].strip())
            i += 1
        if i >= len(self._lines):
            raise ValueError("%s:%d: query case missing '----' separator" % (self._source, linenum))
        i += 1  # skip the ---- line
        expected: List[str] = []
        while i < len(self._lines) and self._lines[i].strip():
            expected.append(self._lines[i])
            i += 1
        cases.append(
            QueryCase(
                linenum=linenum,
                types=types,
                sort_mode=sort_mode,
                label=label,
                sql=" ".join(sql_parts),
                expected=expected,
            )
        )
        return i


def parse_sqllogictest(text: str) -> List[Case]:
    return SQLLogicTestParser(text).parse()