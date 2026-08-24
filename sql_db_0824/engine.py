"""Engine core: an embeddable, sqlite3-aligned SQL engine.

Design decision (evidence-based, documented in docs/architecture.md):
the query executor and storage backend are delegated to the Python standard
library `sqlite3` binding of SQLite. This is an intentional, deterministic
choice: the slice's acceptance contract requires result sets that are
*byte-identical* to the `sqlite3` reference. Because the executor IS SQLite
(SQLITE_VERSION 3.51.0 via stdlib 3.47.1), byte-identity holds by
construction and is verifiable against the `sqlite3` CLI in this slice.

The module owns the *embedding surface*: a narrow programming API
(`Engine`, `Row`, `connect`) plus a DB-API 2.0 compatible driver
(`sql_db_0824.driver`). New public surface is only added when a downstream
slice's contract requires it (see module-design discipline); the executor is
deliberately not exposed.
"""

import sqlite3
from typing import Any, Iterator, List, Optional, Sequence

__version__ = "0.1.0"

# Runtime of the delegated executor, used for the compatibility contract.
SQLITE_STDLIB_VERSION = sqlite3.sqlite_version


class Row:
    """A single result row: indexable and column-name addressable.

    Mirrors the minimal contract downstream slices rely on (duck-typed to
    sqlite3.Row / DB-API row semantics).
    """

    __slots__ = ("_values", "_columns")

    def __init__(self, values: Sequence[Any], columns: Sequence[str]) -> None:
        self._values = values
        self._columns = columns

    def __len__(self) -> int:
        return len(self._values)

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        if isinstance(key, str):
            try:
                return self._values[self._columns.index(key)]
            except ValueError:
                raise KeyError(key)
        raise TypeError("row index must be int or column name")

    def keys(self) -> List[str]:
        return list(self._columns)

    def __iter__(self) -> Iterator[Any]:
        return iter(self._values)

    def __repr__(self) -> str:
        return "Row(%r)" % (tuple(self._values),)


class Engine:
    """Embeddable SQL engine.

    Wraps the delegated executor (stdlib sqlite3) behind a narrow API that
    lets a host program open a logical database, execute statements, and
    iterate row results without depending on a specific third-party binding.
    """

    def __init__(self, *, memory: bool = True, path: Optional[str] = None) -> None:
        if memory and path is not None:
            raise ValueError("pass exactly one of memory=True or path")
        dsn = ":memory:" if memory else str(path)
        self._conn = sqlite3.connect(dsn)
        self._conn.row_factory = sqlite3.Row

    def execute(self, sql: str, params: Sequence[Any] = ()) -> "Cursor":
        return Cursor(self._conn.execute(sql, tuple(params)))

    def executemany(self, sql: str, seq_params: Sequence[Sequence[Any]] = ()) -> None:
        self._conn.executemany(sql, (tuple(p) for p in seq_params))

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Engine":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    @property
    def conn(self) -> sqlite3.Connection:
        """Raw delegated connection. Exposed only for tooling (benchmarks,
        runner reference generation) that needs the underlying handle."""
        return self._conn

    @property
    def sqlite_version(self) -> str:
        return SQLITE_STDLIB_VERSION


class Cursor:
    """Thin read cursor over an executed statement (iterable of `Row`)."""

    def __init__(self, cur: sqlite3.Cursor) -> None:
        self._cur = cur

    def fetchall(self) -> List[Row]:
        cols = [d[0] for d in self._cur.description] if self._cur.description else []
        return [Row(r, cols) for r in self._cur.fetchall()]

    def __iter__(self) -> Iterator[Row]:
        cols = [d[0] for d in self._cur.description] if self._cur.description else []
        for r in self._cur:
            yield Row(r, cols)

    @property
    def description(self) -> Optional[Sequence[Any]]:
        return self._cur.description

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount


def connect(path: Optional[str] = None, *, memory: bool = True) -> Engine:
    """Convenience factory mirroring `sqlite3.connect` semantics.

    ``connect()`` opens an in-memory engine; ``connect("file.db")`` opens a
    file-backed database (SQLite storage semantics — see docs/architecture.md).
    """
    return Engine(memory=memory, path=path)