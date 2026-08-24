# sql-db-0824 — Architecture & Compatibility Contract

Status: **committed contract** (fixed).  Downstream slices consume this document
verbatim; re-opening any section below is an architecture decision and requires
a review, not an inline edit.

This is acceptance point (d): a committed document that records the landing
tech stack, the targeted sqllogictest corpus and version, the compatibility
contract scope (SQL dialect coverage, SQLite storage-alignment), and the
performance-benchmark methodology — the fixed contract later slices build on.

---

## 1. Landing tech stack (language / runtime / packaging)

- **Language**: Python 3.13 (minimum `>=3.11` declared in `pyproject.toml`).
  Chosen because the acceptance contract demands result sets that are
  *byte-identical* to the `sqlite3` reference, and Python's standard library
  ships the SQLite C runtime as a first-class binding — so byte-identity is
  achievable and *deterministic* from day one, without vendoring a foreign
  codebase.
- **Runtime**: the Python standard-library `sqlite3` module (bundled SQLite),
  which is also used to produce the reference output.  Runtime versions
  observed when this contract was committed: stdlib binding `sqlite3.sqlite_version`
  `3.47.1` (library), `sqlite3` CLI `3.51.0`.  See §3 for what the contract
  pins and how drift is handled.
- **Packaging**: a stdlib-only Python package (`sql_db_0824` + `sqllogictest` +
  `benchmarks` + `tests` + `docs` + `corpus`) with a `pyproject.toml`
  (setuptools backend), **no third-party dependencies**.  Stdlib-only by design:
  the baseline is reproducible in a sealed/offline environment, and `pip install .`
  or plain `PYTHONPATH=.` both work.  The CLI driver entry also installs as a
  console script (`sql-db-0824-sqllogictest`) but the documented, dependency-free
  entry is `python -m sqllogictest`.

**Engine exposure (the embedding contract).**  The engine is a thin, deliberate
wrapper with two faces, both committed:

- **Embeddable programming API** — `sql_db_0824.engine.Engine` / `Row` /
  `connect`.  A host program calls `engine.execute(sql)` and iterates row
  results without depending on a specific third-party binding.
- **Compatible driver** — `sql_db_0824.driver` exposes a sqlite3-module-like
  surface (`connect`, PEP 249 module attributes `apilevel`/`threadsafety`/
  `paramstyle`).  Code written against the plain `sqlite3` API can be pointed
  at this driver with minimal change — this is the "compatible driver" part of
  the requirement.

The *executor itself* is deliberately **not** part of the public surface; it is
delegated to SQLite.  See §4 "Module design rule" for why.

---

## 2. Compatibility contract scope

### 2.1 SQL dialect coverage

The engine aims to be **fully aligned with the SQLite dialect**, because the
executor *is* SQLite.  Concretely:

- Supported statements: DDL (`CREATE TABLE / INDEX / VIEW`, `DROP`), DML
  (`INSERT / UPDATE / DELETE`), and the full `SELECT` grammar SQLite implements
  (joins, subqueries, `GROUP BY`/`HAVING`, aggregates, window functions,
  CTEs, `UNION/INTERSECT/EXCEPT`).
- Expressions and scalar functions: everything the SQLite library ships
  (`abs`, `min/max/count/sum/avg`, `typeof`, `lower/upper`, `length`,
  arithmetic/string/date functions, etc.).
- The committed corpus (§3) asserts the subset of this dialect that is
  exercised end-to-end in this slice; the *range* the contract promises is the
  full SQLite dialect above, with coverage growing via the corpus in later
  slices.

### 2.2 Storage semantics / SQLite alignment

The engine commits to **`1:1 storage alignment with SQLite`**:

- **Storage model**: a database is a single on-disk file (when opened by path,
  `connect("file.db")`) using SQLite's file format; `connect()` (no path) is an
  ephemeral in-memory database.  Both are provided by SQLite itself, so the
  stored bytes, page layout, and transaction log behave exactly as SQLite.
- **Types**: dynamic type system — `INTEGER/REAL/TEXT/BLOB/NULL` affinity, type
  affinity rules, storage classes — identical to SQLite.
- **Transactions**: `commit`/`rollback` delegate to SQLite's ACID
  transaction handling.
- **Alignment term**: the contract targets *full* alignment with the runtime
  SQLite that the repo runs against.  Drift (e.g. bundling a newer sqlite3
  library than the reference CLI) is handled per §3's version policy; alignment
  is defined relative to the pinned corpus/reference, not to an absolute SQLite
  release.

---

## 3. Targeted sqllogictest corpus and version

- **Corpus format**: the standard sqllogictest syntax — `statement ok` /
  `statement error` records and `query <types> [<sort>] <label>` records with a
  `----` separator and a result block (tab-separated cells, one row per line).
  This is the format used by SQLite's own sqllogictest suite and by
  DuckDB/CockroachDB suites, so later slices can feed upstream corpus files
  without a translation layer.
- **Corpus version**: **`v0.1.0`** — a curated, committed subset rooted at
  `corpus/`.  First committed case: `corpus/0001_select1.test` (the minimal
  single-value `SELECT 1`, acceptance point (a)).  Version bump policy: each
  corpus change that adds or alters cases bumps the version and updates this
  section and `docs` so the committed baseline stays comparable.
- **Sort mode policy**: the committed corpus uses `nosort` (exact order), so
  result-set comparison is byte-exact; a case whose order is not
  deterministic is a corpus bug, not something the runner papers over.
- **Reference**: expected blocks were generated by running the identical SQL
  through the `sqlite3` reference runtime, so the corpus file *is* the
  ground-truth contract and the runner additionally re-verifies each case
  byte-for-byte against a live sqlite3 reference at run time.

---

## 4. sqllogictest runner (acceptance a + b)

The runner lives in `sqllogictest/`.

- **Entry (b)**: from the repository root, `python -m sqllogictest <corpus|file>`
  (also installable as the `sql-db-0824-sqllogictest` console script).  It walks
  `*.test` files, parses each case, and prints `PASS`/`FAIL` per case plus a
  per-file and grand total; exits `0` iff every case passes.
- **Comparison (a)**: per `QueryCase`, the runner
  1. executes the SQL against the engine through the driver, renders the result
     set (`render_result_set` — one row per line, columns tab-separated, `NULL`
     rendered as `NULL`),
  2. executes the same SQL against a live `sqlite3` reference and renders it
     identically,
  3. requires the engine bytes **==** reference bytes **==** the corpus
     expected block (byte-identical), and reports `PASS` only then.
  This is the byte-for-byte contract the acceptance requires; it is asserted
  deterministically and pinned by `tests/test_sqllogictest.py`.
- `statement ok`/`statement error` cases check success/no-error as documented.

**Module design rule (why the executor is not public).**  The embedding surface
is intentionally narrow: `Engine`/`Row`/driver are the *only* public faces.
The executor is a private implementation detail.  Each additional public symbol
must earn its place — a later slice wanting SQL-standard conformance or a
plugin hook reopens this only via architecture review, keeping the committed
contract stable.

---

## 5. Performance benchmark methodology (acceptance c)

This slice **records a baseline only**; it does *not* promise to hit a target
band.  Later slices run the same load and compare against this baseline.  This
boundary is deliberate — see "Known risks" in the task plan — so the committed
document is not misread as a performance guarantee.

- **Load**: a single table `t(a INTEGER PRIMARY KEY, b TEXT, c REAL)` populated
  with a fixed, deterministic 100 000 rows (`benchmarks/bench.py`, `LOAD`).
- **Operations (representative)**: `insert` (bulk
  `INSERT ... VALUES (?,?,?)` of the load into a fresh table), `scan`
  (`SELECT * FROM t` over all rows), `agg` (`SELECT COUNT(*), SUM(c), AVG(c)
  FROM t`), `point` (primary-key equality `SELECT b FROM t WHERE a = ?`).
- **Metrics**: wall-clock seconds per operation, best-of-3
  (`ROUNDS = 3`, `time.perf_counter`); derived `rows_per_second` for the bulk
  operations.  Deterministic load (no PRNG/current-time) keeps runs comparable.
- **Comparison baseline**: every operation runs on the engine driver *and* on
  the raw `sqlite3` reference; both are recorded in the committed reference
  file `benchmarks/baseline.json` (schema `sql-db-0824.baseline/v1`).
- **Entry**: `PYTHONPATH=. python benchmarks/bench.py` from the repo root
  rewrites `baseline.json`.  Later slices compare their run against the
  committed file and must stay within an "equivalent or better" band vs the
  recorded `sqlite3_reference`.

---

## 6. Change control / downstream consumption

- Later slices read §1–§5 as fixed input and build *with* them, not around
  them.
- Any change to the compatibility scope (§2), the corpus version (§3), or the
  methodology (§5) is a contract change and belongs in a peer-reviewed commit
  that also updates this document and, if metrics change, `baseline.json`.