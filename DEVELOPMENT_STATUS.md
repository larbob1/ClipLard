# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 71bd7dbfa42f822a810f36c279c21e1be300bd9f

## Implemented
- Cycle 236: cycles 233 and 234 all four CI jobs passed; cycle 235 both Linux jobs passed, Windows pending at inspection. Added strict desktop text page/patch contracts tied to selected replay, exact source/local coordinates, bounded page/coverage, manual markers, plain Unicode text and 16 KiB UTF-8 request serialization. Web Crypto independently validates revision digest and unchanged visible cue hashes; changed cues bind to exact supplied original hashes. Backend remains responsible for complete base and SRT verification. Synthetic acceptance/rejection and digest fixtures added. Source verification only; CI/compiler pending. No native routes or UI yet.
- Prior cycle: bounded text retrieval and correction preview CLI.

## Next
1. Verify CI and resolve regressions.
2. Connect fixed native caption page/correction preview IPC using bounded stdin, frontend request snapshots and awaited digest checks.
3. Implement transient caption UI; persistent revisions and timing edits require separate design. Native validation and production conversion remain gated.

NOT RELEASE READY.
