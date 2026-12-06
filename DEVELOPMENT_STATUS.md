# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 472eeebb014904f448e0474e94c42253e50e88c5

## Implemented
- Cycle 200: cycles 197 and 198 CI passed all four jobs; cycle 199 Linux jobs passed, Windows pending at inspection. Added proportional read-only SVG highlight timeline, exact millisecond timestamp formatting, selected duration and coverage summary, and ranked table detail fallback for subpixel spans. Pure geometry validates ranges, count and nonoverlap; retains ranked order. Isolated installed TypeScript strict compilation and 31 geometry/format assertions passed (no downloads). Regression discovery and static UI wiring guard added. Full React/Tauri build and interactive rendering not tested; no playback, editing, candidate creation or publishing.
- Prior cycle: explicit desktop long-highlight review interface.

## Next
1. Verify CI and fix regressions; run existing installed-compiler contract checks where possible.
2. Audit advisory-to-production conversion requirements and build a read-only eligibility preflight without enabling conversion.
3. Native testing and production conversion remain gated.

NOT RELEASE READY.
