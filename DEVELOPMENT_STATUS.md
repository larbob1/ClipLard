# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: ca19d92fec085f65f3155825eb845611eea0e5c6

## Implemented
- Cycle 176: cycle 175 Linux 3.13 CI job 145875971527 ran 835 tests, 826 passed, nine skipped; crop-selection, highlight source and reconciliation regressions passed. Linux 3.12 passed; Windows pending; cycle 174 matrix all four passed. Long-transcription claim now checks existing run ownership and requested window state/attempts in one scoped SQL statement under the existing writer transaction (two statements to one, not a latency claim). Preserved run-active precedence, missing-window and exhausted-attempt rejection. Automatic crop selection explicitly requires current approved candidate state as well as exact stored candidate equality; claim checks remain unchanged. Added two synthetic regression tests; new CI pending. No schema, permissions, execution, resource thresholds or retry policy changes.

## Next
1. Verify cycle 176 CI and correct regressions.
2. Audit long-transcription status and cache validation for redundant reads and bounded metadata processing without weakening source checks.
3. N001/native validation and existing approval gates remain outstanding.

NOT RELEASE READY.
