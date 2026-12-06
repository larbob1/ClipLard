# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 6443d0afb49b0fe77ca98314a5e61a5343e6773b

## Implemented
- Cycle 221: cycles 218 and 219 all four CI jobs passed; cycle 220 both Linux jobs passed, Windows pending at inspection. Added fixed read-only caption compatibility IPC with bounded integer trim validation, closed caption modes, exact lineage/review/proposal/compatibility digest arguments and frontend response validation. Explicit opt-in panel under selected lineage; local millisecond trim inputs, mode selection, reset, source and edited-local interval display, caption coverage/count/encoded size and exact compatibility recheck. No preview on mount, stale responses hidden after edits or selection changes. Static inventory and route/UI guards updated. Source verification only; compiler, native, interactive and CI execution pending. No caption text or media export, editing writes, production conversion or rendering.
- Prior cycle: read-only compatibility CLI and strict desktop response contract.

## Next
1. Verify CI and resolve regressions; obtain compiler-backed checks where available.
2. Design bounded advisory edit draft metadata and retention semantics, separate from production revisions; review whether exact compatibility inputs must be retained for reopening.
3. Native validation and production conversion remain gated.

NOT RELEASE READY.
