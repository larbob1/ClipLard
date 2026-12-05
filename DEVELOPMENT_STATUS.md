# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: d88c3bd9e0920aa59f0d06cf8988d4b05f45ae97

## Implemented
- Cycle 159: cycle 158 Linux Python 3.13 job 145866428648 ran 808 tests, 799 passed, nine skipped; both new selection regressions passed. Both Linux jobs passed, Windows pending; cycle 157 matrix all four passed. Added bounded guarded JSON routing predicate before the 200-candidate window to exclude known opposite-device transcription and fixed-profile render hints; selected records still require digest/scope validation and atomic claim checks. Invalid/malformed hints remain in the validation window, unknown transcription device rejected. Device routing is not a queue integrity audit: opposite-device records may be skipped without digest verification; SQL may still scan queue rows, and 200 same-device policy-blocked records can still obscure later work. Updated previous cap test and added two tests for 205 opposite-device render records in both directions, retained 200 compatible-candidate gate bound, and corrupt selected requests. New CI pending; no schema, dependency, permission or native changes.

## Next
1. Verify cycle 158/159 CI and correct regressions.
2. Review remaining same-device policy-blocked selection cap and malformed task diagnostics without automatic recovery or weakened claim checks.
3. N001/native validation remain outstanding; preserve external and release gates.

NOT RELEASE READY.
