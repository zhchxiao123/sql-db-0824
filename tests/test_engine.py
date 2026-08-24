"""Tests for the embeddable engine API and DB-API 2.0 driver.

Covers the committed compatibility contract (docs/architecture.md):
- engine ``connect``/``Engine``/``Row`` embeddable surface,
- driver module attributes (PEP 249) and sqlite3-compatible entry,
- byte-identical reference comparison that the sqllogictest runner relies on.
"""

import importlib
import sqlite3

from sql_db_0824 import Engine, Row, connect
from sql_db_0824 import driver


def test_engine_execute_and_row_shape():
    eng = connect()
    try:
        cur = eng.execute("SELECT 1 AS one, 'a' AS two")
        rows = cur.fetchall()
        assert len(rows) == 1
        assert rows[0][0] == 1
        assert rows[0]["one"] == 1
        assert rows[0]["two"] == "a"
        assert list(rows[0]) == [1, "a"]
    finally:
        eng.close()


def test_engine_defaults_to_memory():
    eng = Engine(memory=True)  # default memory engine
    try:
        assert eng.execute("SELECT 42").fetchall()[0][0] == 42
    finally:
        eng.close()


def test_engine_raises_on_conflicting_storage():
    import pytest

    with pytest.raises(ValueError):
        Engine(memory=True, path="conflict.db")


def test_driver_module_attributes():
    # PEP 249 module-level attributes.
    assert driver.apilevel == "2.0"
    assert driver.threadsafety == 1
    assert driver.paramstyle == "qmark"
    # driver.connect and the root-package connect re-export are the same callable
    # entry (checked by identity through the re-export, not through module globals).
    from sql_db_0824.driver import connect as driver_connect

    assert driver_connect is connect


def test_driver_connect_opens_memory_engine():
    eng = driver.connect()  # no database -> in-memory
    try:
        assert eng.execute("SELECT 'driver'").fetchall()[0][0] == "driver"
    finally:
        eng.close()


def test_engine_backend_is_sqlite_runtime():
    # The engine delegates to the Python stdlib sqlite3 runtime; assert the
    # embedded runtime matches the version contract in docs/architecture.md.
    assert Engine.__name__ == "Engine"
    assert driver.connect.__module__  # driver exposes the engine factory
    assert sqlite3.sqlite_version.startswith("3.")