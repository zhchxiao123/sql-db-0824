"""sql-db-0824 — an embeddable, SQLite-aligned SQL engine exposed as a
DB-API 2.0 compatible driver plus a small programming API.

See docs/architecture.md for the committed compatibility contract
(language/runtime/packaging, SQL dialect coverage, storage-alignment
commitments) and docs/architecture.md §"performance benchmark methodology"
for the committed baseline methodology.
"""

from .engine import Engine, Row, __version__
from .driver import connect

__all__ = [
    "Engine",
    "Row",
    "connect",
    "__version__",
]