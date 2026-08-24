"""DB-API 2.0 compatible driver for the sql-db-0824 engine.

Exposes a sqlite3-module-compatible surface (``connect``, Connection/Cursor
duck semantics, ``register_*`` is intentionally absent in this slice). The
driver contract is committed in docs/architecture.md:
- ``connect(database=None)`` opens an in-memory engine; a path string opens a
  file-backed database with SQLite storage semantics.
- Connection semantics are carried by :class:`sql_db_0824.engine.Engine` and
  transaction methods delegate to the underlying SQLite connection.
"""

from typing import Any, Optional

from .engine import Engine, Row, __version__

__all__ = [
    "connect",
    "Engine",
    "Row",
    "apilevel",
    "threadsafety",
    "paramstyle",
    "__version__",
]

# DB-API 2.0 module-level attributes (PEP 249).
apilevel = "2.0"
threadsafety = 1  # threads may share the module but not connections
paramstyle = "qmark"  # SQLite uses ``?`` placeholders via the delegated binding


def connect(database: Optional[str] = None, *args: Any, **kwargs: Any) -> Engine:
    """Open an engine connection (sqlite3.connect-compatible entry).

    ``database`` omitted/None → in-memory database.  A path string → a
    file-backed database using SQLite storage semantics.
    """
    return Engine(memory=database is None, path=database)