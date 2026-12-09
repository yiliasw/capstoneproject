# API Performance Report

**Author:** Jake (Backend & Data Management Lead)

## Method

`src/backend/benchmark.py` timed the ten endpoints the dashboard calls, using `requests` and `time.perf_counter()`. Each endpoint received 30 requests against the full 100,000-student database, served locally by one uvicorn worker. "First request" is the first call after the server starts, before anything is cached.

## Findings

The baseline revealed two bottlenecks. First, every query joined all five student tables, even when it needed only one or two. Counting students across the five-table join took 117 ms, compared with 0.1 ms on the `students` table alone. Second, `/stats/correlations` took 2.2 seconds because it moved all 100,000 rows into pandas on every request.

## Optimizations

1. **Join only the tables a query needs.** `join_and_filter()` now adds a table only when the query's columns or filters use it. The summary query dropped from 106 ms to 29 ms, and dropout-by-income from 143 ms to 37 ms.
2. **Compute correlations in SQL.** SQLite now calculates the Pearson totals (Σx, Σx², Σxy) in one pass, so no rows are sent to Python. The first request dropped from 2.2 s to 0.6 s, with identical values.
3. **Cache statistics.** Stats results are stored in memory per filter combination. Any upload, edit or delete clears the cache, so results are never stale. Repeat calls take 3–4 ms.
4. **Indexes on filter columns.** Indexes on `semester`, `course_type`, `family_income_level` and similar columns cut a filtered page fetch from 36 ms to 23 ms. They do not help filters matching a third of students (income = Low), where SQLite reads most rows anyway.

## Results

Median of 30 requests, in milliseconds:

| Endpoint | Before | After: first request | After: repeat |
|---|---:|---:|---:|
| `/data/retrieve` (100 rows) | 143 | 37 | 19 |
| `/data/retrieve` (offset 90,000) | 170 | 49 | 52 |
| `/data/retrieve` (3 filters) | 56 | 54 | 49 |
| `/stats/summary` | 121 | 49 | 3 |
| `/stats/dropout-by` (income) | 151 | 43 | 4 |
| `/stats/correlations` | 2,213 | 627 | 4 |
| `/students/{id}` | 4 | 10 | 5 |

Every dashboard endpoint now responds in under 100 ms, except the first correlations call after a data change.

## Limitations and Next Steps

The cache lives inside one server process. With several workers, a write clears only one worker's cache, and risk scores written outside the API never clear it. A shared cache such as Redis would fix both problems. Filtered retrieval (about 50 ms) is now the slowest request; a composite index on `(study_mode, semester)` may help.

---

### Appendix: index measurements (raw SQL, average of 20 runs)

| Query | With indexes | Without |
|---|---:|---:|
| Page of students: Low income, Online, semester 3 | 22.8 ms | 35.8 ms |
| Count where semester = 3 | 0.6 ms | 12.5 ms |
| Summary where course_type = STEM | 23.6 ms | 33.4 ms |
| Dropout by semester where income = Low | 40.9 ms | 42.1 ms |

To reproduce: start the API (`uvicorn src.backend.main:app`) and run `python -m src.backend.benchmark`.
