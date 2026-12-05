# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: dade073de96d5678a57db658ac1c2b491aff99ea

## Implemented
- Cycle 144 (N005): Clips workspace read-only timeline, composition and export review panel with manually supplied exact campaign/target and saved revision/hash references, fixed profiles, optional exact branding and explicit selected-export hash. Reuses existing preflights; bounded summary excludes caption text, logo bytes and full keyframe/cue arrays. One fixed 2048-byte stdin IPC handler, exact selection echo and typed summary validation, clears results on input/refresh, no rendering or publication. Three new Python fixture tests and updated IPC inventory. Native UI/TSX/Rust compilation not run; large source hashes may exceed existing ten-second desktop timeout. CI pending.
- N004 CI 47578319885: tests (ubuntu-latest, 3.13): success; tests (windows-latest, 3.12): success; tests (windows-latest, 3.13): success; tests (ubuntu-latest, 3.12): success.

## Next
1. Verify N004/N005 CI; correct regressions.
2. N006 expanded offline integration testing.
3. N001 remains blocked; native compile and interactive validation outstanding.

NOT RELEASE READY.
