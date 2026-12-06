# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: f2649f201360694dd3aad32a2ba28c8acfa9e33e

## Implemented
- Cycle 235: cycles 232 and 233 all four CI jobs passed; cycle 234 both Linux jobs passed, Windows pending at inspection. Added explicit caption text page and read-only correction-preview CLI routes, shared eligibility-checked reconstruction, bounded 16 KiB UTF-8 stdin request with strict duplicate/shape/selection guards, exact base and complete replacement list, deterministic paged revision, no implicit migration or diagnostic persistence. Added synthetic CLI tests for text/timing, correction reconstruction, malformed inputs, generic errors, database preservation and revoked permission. Source verification only; new CI pending. Desktop contracts, IPC/UI and persistence remain outstanding.
- Prior cycle: internal bounded caption text retrieval.

## Next
1. Verify CI and resolve failures.
2. Add strict desktop text page/patch/revision response contracts and native bounded stdin IPC routes.
3. Implement transient caption correction UI, clearing text on selection changes or failed eligibility. Persistent revisions and timing edits require separate design. Native validation and production conversion remain gated.

NOT RELEASE READY.
