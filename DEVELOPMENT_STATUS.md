# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 4e9c2dcdec2a6988566087d7f8ab708bac076732

## Implemented
- Cycle 201: cycles 198/199 all four CI jobs passed; cycle 200 both Linux jobs passed, Windows pending at inspection. Audited production candidate and transcript readers: legacy Transcript caps audio at 600000 ms and candidate rows depend on eligible production transcripts. Added read-only long-transcription-proposal-preflight CLI requiring exact review and proposal fingerprints, regenerating review under existing source eligibility/journal payload checks. Reports range compatibility, simulation/evidence/legacy duration blockers and unconditional runtime, media duration and production lineage adapter blockers. No candidate or transcript insertion, no authorization. Added synthetic exact review, stale settings, scope, revoked permission and database preservation regression. Source checks only; CI pending. Native validation and production adapter remain deferred.
- Prior cycle: proportional highlight timeline.

## Next
1. Verify CI and fix regressions.
2. Expand preflight tests for long duration and non-simulated recorded evidence; prepare strict desktop preflight response contract.
3. Design production lineage adapter without enabling writes; native validation remains gated.

NOT RELEASE READY.
