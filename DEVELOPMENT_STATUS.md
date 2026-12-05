# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 36e0d25ebd67db3fcd53672fa9c7703807065ddb

## Implemented
- Cycle 124 (F002): reproduced LIKE underscore wildcard defect in a disposable in-memory SQLite database: two valid similarly named user tables excluded by historical predicate, both retained by literal-prefix GLOB. Corrected read-only schema inventory to case-normalized literal sqlite_ prefix exclusion; added regression test covering two tables, a view, genuine SQLite autoindexes, privacy, byte preservation and historical predicate. Inventory checks names/types only, not full definitions. No schema or repair changes. CI pending.
- F001 CI 47573405480: tests (ubuntu-latest, 3.13): success; tests (ubuntu-latest, 3.12): success; tests (windows-latest, 3.13): in_progress; tests (windows-latest, 3.12): success.

## Validation
- Isolated in-memory SQLite reproduction: old filter returned zero user tables; corrected filter returned both. New repository regression test pending CI. No user database access.

## Next
1. Verify F001/F002 CI; correct regressions.
2. F003 desktop source consistency audit.
3. F004 inline focus source coverage.
