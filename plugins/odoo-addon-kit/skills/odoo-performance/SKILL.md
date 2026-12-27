---
name: odoo-performance
description: Find and fix slow Odoo 17-20 code - measure first (query counts and times in the request log, Odoo's built-in profiler, assertQueryCount in tests, EXPLAIN on the database), then fix the usual causes - queries inside loops over records (N+1), filtering in Python instead of the domain, missing indexes, stored computed fields with wrong dependencies, record-by-record create/write, heavy crons - and prove the gain with numbers. Use when the user says a list, form, report, import, cron or API call in Odoo is slow, asks to optimise a module, or reviews code for performance.
argument-hint: "[module path or slow screen/action]"
---

# Odoo performance

Measure, change one thing, measure again. Do not optimise what you have not measured.

## 1. Measure where the time goes

- **Request log** (always on): each werkzeug line ends with `<query count> <SQL seconds> <other seconds>`.
  Thousands of queries = N+1; few queries with high SQL time = a slow query; low SQL time = Python or rendering.
  The odoo-log-triage skill (Odoo DevOps Kit) summarises a log by endpoint.
- **Built-in profiler**: in developer mode, the debug menu > "Enable profiling" (or `/web/set_profiling` routes),
  run the slow action, then open Settings > Technical > Profiling: SQL and Python call stacks with times. In code
  or a test: `from odoo.tools.profiler import Profiler` and `with Profiler(): ...`.
- **Query count in a test** (regression guard, 17-20):
  ```python
  with self.assertQueryCount(__system__=12):   # or assertQueryCount(12)
      records._compute_total()
  ```
- **SQL**: run on a staging copy with `--log-level=debug_sql` briefly, or take the slow query and
  `EXPLAIN (ANALYZE, BUFFERS)` it in psql: sequential scans on big tables point at missing indexes.

## 2. Scan the code for the usual traps

```bash
python3 scripts/perf_scan.py <module path>
```

(`scripts/` is this skill's folder.) It reports, with `file:line`: queries and writes inside loops over records
(`query-in-compute-loop` first: these run on every list load), `len(search())`, `search(...).filtered(...)`,
stored computes without `@api.depends`, and Many2one fields used by a One2many without an index. Hints are leads:
a per-record `search_count` in a constraint on one record is fine; the same in a compute on a list of 80 is not.

## 3. Fix

See `references/patterns.md` for before/after code. The main moves:

- **One query for the set**: replace per-record `search_count`/`search` with one `_read_group` (17-20, internal
  API) grouped by the parent, then map the results; read related values with `mapped()` (prefetch loads them in
  batches).
- **Let the database filter**: put conditions in the domain, not in `filtered()`; use `search_count` and
  `limit=1` + `exists`-style checks instead of loading everything.
- **Batch writes**: `create([vals, vals, ...])` once, `records.write(vals)` once for the same values; avoid
  `write` inside loops that changes one field per record when one grouped write per value works.
- **Indexes**: `index=True` on Many2one fields that are searched or used as One2many inverse; `index="trigram"`
  for `ilike` searches on big text columns; `index="btree_not_null"` when most values are empty. Field changes need
  `-u` to create the index.
- **Stored computed fields**: exact `@api.depends` (only what the compute reads); a field that changes on every
  write of a busy model and is shown rarely may be better non-stored, or the other way round for one used in
  domains, sorting and grouping.
- **Avoid accidental work**: `sudo()` and `with_context()` inside loops create new environments and break
  prefetching; call them once on the whole recordset. `read()` or `search_read()` with explicit fields for big
  exports. Do not fetch binary fields you do not show.
- **Crons and imports**: process in batches (`limit` + loop), commit progress (`_commit_progress` 19-20,
  `_notify_progress` 18) so a timeout does not redo everything; keep each batch under `limit_time_real_cron`.

## 4. Prove it

Run the same measurement as in step 1 before and after, on the same data (a copy of production for real
volumes, or a test that creates a few hundred records). Report the query count and time before and after, and add
an `assertQueryCount` test when the fix is about query counts, so it does not regress.
