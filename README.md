# sql-db-0824

An embeddable, SQLite-aligned SQL engine exposed as a DB-API 2.0 compatible
driver, with a committed sqllogictest runner and a performance-baseline method.

This repository is the **fixed-contract home** for the ongoing sql-DB slicing
work. Later slices consume the contracts committed here — do not re-open them
without an architecture review.

## Layout

- `sql_db_0824/` — the engine: embeddable programming API (`Engine`, `Row`,
  `connect`) + DB-API 2.0 compatible driver (`sql_db_0824.driver`).
- `sqllogictest/` — the sqllogictest runner (parse corpus → execute → compare
  byte-for-byte → report PASS/FAIL).
- `corpus/` — committed sqllogictest corpus files.
- `benchmarks/` — the benchmark script and its committed `baseline.json`.
- `tests/` — pytest suite that pins the acceptance contract.
- `docs/architecture.md` — **the contract**: tech stack, corpus/version,
  compatibility scope, performance methodology.

## Quick start (acceptance points a & b)

```sh
# Run every corpus case; reports PASS/FAIL per case, exits 0 iff all pass.
python -m sqllogictest corpus/
```

```python
from sql_db_0824 import connect
eng = connect()                       # in-memory engine
cur = eng.execute("SELECT 1")
print(cur.fetchall())                 # [Row((1,), '1'] — byte-identical to sqlite3
```

## Tests & benchmark (acceptance c)

```sh
python -m pytest tests/ -q            # pins the accepted contract
python benchmarks/bench.py            # rewrites benchmarks/baseline.json
```

See `docs/architecture.md` for the versioned compatibility contract and the
performance-baseline methodology.