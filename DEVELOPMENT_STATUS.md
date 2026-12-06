# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 8be2efd462e7a9c737bb12d323dc10db49710676

## Implemented
- Cycle 252: cycle 251 CI 47602646149 both Linux jobs passed (Linux 3.13: 926 tests, 916 passed, ten skipped; last-good checkpoint guard passed), Windows pending at inspection. Added exact metadata-only single-record removal selection preview and existing-schema read-only wrapper. Expanded synthetic integration with scope, missing row, deterministic digest, corruption, read-only file and post-revocation checks. Documented proposed confirmation/transaction design, delayed-save resurrection and same-second ABA blockers, backup/erasure limits and native acceptance cases. New CI pending. No removal implementation, schema change, CLI/IPC/UI, user data writes or production authorization.
- Prior cycle: last-good transient correction recovery.

## Next
1. Verify CI and resolve regressions.
2. Design bounded retirement/generation semantics and compare against backup restore and concurrent save behavior before any removal writer; defer actual data deletion and destructive controls.
3. Continue independent frontend contract validation and native acceptance preparation. Native execution and production conversion remain gated.

NOT RELEASE READY.
