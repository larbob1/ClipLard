# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: b23aca56f9ceb18fcf540c0022889267bae36490

## Implemented
- Cycle 152: cycle 151 Linux Python 3.13 job 145862903044 reported 795 tests, 786 passed, nine skipped; all three new export regression methods explicitly passed; both Linux jobs passed, Windows pending at initial review. Cycle 150 matrix all four passed. Source permission hashing now reads exactly observed size plus one growth probe, rejects truncated/growing content and rechecks canonical identity; verified_input rejects oversized/nonregular files before eligibility hash, bounds snapshot copy to expected size plus one probe. Four fixture tests for growth, truncation and pre-hash limits; no permission weakening, schema, dependency or native changes. New tests pending CI. General permission fingerprint remains bounded by observed source size, not a new absolute permission size cap; same-user concurrent filesystem adversary remains out of scope.

## Next
1. Verify cycle 151/152 CI and correct regressions.
2. Audit source snapshot rechecks and recorded metadata preconditions for other local processing paths.
3. N001/native build remain deferred; no dependency installation or release approval.

NOT RELEASE READY.
