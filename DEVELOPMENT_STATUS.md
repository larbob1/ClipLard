# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 7d8c2931c90e6fdf214fcba92a2df609065431a5

## Implemented
- Cycle 199: cycle 196 CI passed all four jobs, cycle 197 three and cycle 198 both Linux jobs passed, remaining Windows jobs pending at inspection. Added explicit scoped desktop long-highlight review panel for completed runs in resumed campaigns, with whole-second duration and proposal limit inputs, ranked source-relative ranges, score and speech coverage, evidence fingerprints and exact recheck. No automatic scoring on panel open; settings edits and history changes invalidate displayed responses; checks duration/provenance against selected history. New static source guard. Source verification only; compiler/native/interactive validation not executed. No production candidate creation, rendering or publishing.
- Prior cycle: fixed bounded long-highlight IPC route.

## Next
1. Verify CI and fix regressions; obtain compiler-backed validation with an installed compiler where available.
2. Add bounded visual timeline preview of advisory highlight intervals and test geometry independently.
3. Keep native testing and production conversion gated.

NOT RELEASE READY.
