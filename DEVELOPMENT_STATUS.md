# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: f9a8bf769219434ae6ff347153bfaa837964fc36

## Implemented
- Cycle 256: cycle 255 CI 47603743271 both Linux jobs passed (Linux 3.13: 937 tests, 927 passed, ten skipped), Windows pending at inspection. Implemented same-snapshot generation-bound v2 removal selection and exact latest-only marker receipt lookup with explicit unknown/current-absence/erasure limits. Expanded synthetic integration and singleton tests for marker identity, supersession, generation drift, missing state and revocation. New CI pending. No deletion writer, CLI/IPC/UI removal, schema change, actual user data or native execution.
- Prior cycle: generation-bound save preparation and confirmation.

## Next
1. Verify CI and resolve regressions.
2. Implement internal confirmed single-row removal transaction with atomic generation rotation, exact selection matching, rollback and concurrent save/removal tests in disposable fixtures only.
3. Review receipt and removal CLI/IPC/desktop confirmation contracts after fixture validation. Native acceptance, actual user deletion and production conversion remain deferred.

NOT RELEASE READY.
