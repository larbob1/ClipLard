# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 449d99e79c7b76545075951b95dd9afa455bff66

## Implemented
- Cycle 166: cycle 165 Linux Python 3.13 CI job 145870694500 ran 821 tests, 812 passed, nine skipped; all three new regressions passed. Linux 3.12 passed; Windows pending at inspection; cycle 164 all four passed. Added negative SQL routing hint for automatic dynamic tasks under enabled crop-generation policy whose unambiguous scoped crop-plan reference or stored digest cannot match. Matching/ambiguous references still undergo complete Python digest, payload, provenance and policy validation; direct claims remain unchanged. Added two synthetic tests for 205 missing-reference records, queue visibility, disabled-policy behavior, wrong digest, duplicate hint and damaged payload. New CI pending. Folder-only and model/interval/payload-only blocked windows remain unresolved; SQL may scan more than 200 rows. No schema, dependencies, permissions or worker execution changes.

## Next
1. Verify cycle 166 CI and correct regressions.
2. Audit remaining folder and model/interval policy-only selection blockers; prioritize safe bounded checks and avoid changing claim behavior.
3. N001/native validation and existing approval gates remain outstanding.

NOT RELEASE READY.
