# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: d7d09947ed7d5d94f214eeb4c36a5547e334b098

## Implemented
- Cycle 223: cycles 220 and 221 all four CI jobs passed; cycle 222 both Linux jobs passed, Windows pending. Staged isolated advisory edit draft DDL with composite campaign/lineage parent key, content-addressed primary key, 4 KiB text byte limit, NUL rejection, digest/timestamp checks, restrictive parent deletion/update and scoped ordered history index. Disposable populated schema-41 fixtures cover exact recipe roundtrip, malformed fields, duplicate and cross-campaign/missing-parent rejection, parent retention, indexed deterministic order and partial DDL rollback. SQL does not attest to canonical payload, parent contents, current permission or quota; these remain application requirements. No installed migration, write route or production conversion. Source verification only; CI pending.
- Prior cycle: canonical editing recipe and exact replay design.

## Next
1. Verify CI and resolve regressions.
2. Install migration 42 transactionally, update health/backup inventories, all downgrade fixtures and populated upgrade/rollback tests.
3. Implement writer-locked exact compatibility reconstruction and explicit draft persistence; native validation and production conversion remain gated.

NOT RELEASE READY.
