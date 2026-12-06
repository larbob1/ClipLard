# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 845478dde5e5bca8ca233143e90800ad46207671

## Implemented
- Cycle 181: cycle 180 Linux Python 3.13 CI job 145882870925 ran 842 tests, 832 passed, ten skipped; both isolation regressions passed. Both Linux jobs passed, Windows pending at inspection; cycle 179 all four passed. D013 partial: explicit configured long-transcription create CLI uses fresh registered model byte verification and exact caller-reviewed config digest, rechecks stored preference/registration inside writer transaction, preserves source eligibility, queues bounded windows without model import, inference, resource claim or cache use. Added explicit retry and stopped-worker recovery CLI with expected attempts and separate confirmation flags. Existing internal create shares locked journal insert; no schema changes. Two synthetic CLI regressions added; CI pending. Duration caller-supplied, runtime unverified, production execution, native inference, desktop controls and downstream conversion remain deferred. No new Codex session, installation or live publishing.

## Next
1. Verify cycle 181 CI and correct regressions.
2. Add bounded long-run listing and explicit runtime/duration verification design before production worker CLI.
3. Batch local dependency provisioning/native validation only with explicit approval; no live publishing.

NOT RELEASE READY.
