# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: bae26c885260377ba4badea81a0627e401b674a4

## Implemented
- Cycle 165: cycle 164 Linux Python 3.13 CI job 145870212990 ran 818 tests, 809 passed, nine skipped; both stale-profile and ambiguous-profile regressions passed. Linux 3.12 passed; Windows pending at inspection; cycle 163 all four passed. Device routing now requires unambiguous relevant JSON fields before filtering; selected request digest/scope validation unchanged. Explicit transcription claim rejects unknown/missing device before slot or attempt changes. Added three tests for duplicate/escaped device hints, direct invalid claims, and agreement between real crop model/interval policy changes, read-only inspection, selection and atomic claim. New CI pending. Crop-plan-only and folder-only starvation remains unresolved; no unsafe path/plan shortcuts, schema, dependencies, permission or worker execution changes.

## Next
1. Verify cycle 165 CI and correct regressions.
2. Investigate bounded safe crop-plan digest/reference prefiltering and queue visibility; preserve full plan and claim checks.
3. N001/native validation and existing approval gates remain outstanding.

NOT RELEASE READY.
