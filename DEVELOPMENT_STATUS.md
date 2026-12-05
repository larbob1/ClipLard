# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 2fbfebd89f3b8524494b768b08cf535c4e0a8261

## Implemented
- Cycle 164: cycle 163 Linux Python 3.13 CI job 145869664828 ran 816 tests, 807 passed, nine skipped; queue contract static wiring passed, compiler-backed suite skipped because compiler unavailable (cycle 163 isolated local evidence retained). Both Linux jobs passed; Windows pending at inspection; cycle 162 all four passed. Added conservative render-only SQL hint to exclude recognized automatic profile mismatches involving dynamic layouts before the 200-candidate limit; malformed/unknown/duplicate-key hints remain for validation, manual and fixed-to-fixed behavior preserved. Full Python dynamic policy, digest/scope and atomic claim checks remain. Added two synthetic regressions covering 205 stale same-device records, inspection visibility, manual/fixed-profile behavior and duplicate-key semantics. New CI pending. This does not resolve folder/crop-plan-only mismatch starvation, and SQL may scan more rows than the bounded Python examination. No schema, permission, worker execution or dependency changes.

## Next
1. Verify cycle 164 CI and correct regressions.
2. Review duplicate-key device-routing semantics and remaining policy-blocked windows; preserve full selected-request validation.
3. N001/native validation and existing approval gates remain outstanding.

NOT RELEASE READY.
