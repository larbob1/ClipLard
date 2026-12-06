# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: d6af18fe910594406d87b40cc9317911dff567ec

## Implemented
- Cycle 341: cycle 340 desktop CI 47623452490 and both Linux Python CI 47623452448 jobs passed; Windows pending at inspection. Cycle 339 Windows 3.13 failed one dependency-inventory subprocess timeout (15 seconds); raised only this test's bounded timeout to 60 seconds, assertions unchanged. Staged bounded desktop export compatibility CLI with exact preset and hash-bound draft identity in existing read transaction, no arbitrary cover path. Two fixture tests; new CI pending. Desktop bridge/UI not exposed. No schema or publication authority changes.

## Next
1. Verify cycle 341 Python CI and timeout behavior; fix regressions first.
2. Add strict frontend export compatibility contract and fixed bounded native bridge.
3. Connect explicit export compatibility controls to loaded draft previews; native acceptance remains deferred.

NOT RELEASE READY.
