# Development status

Date: 2026-12-06
Version: 0.1.0-dev
Branch: main
Prior baseline: 6945b8267e439d53a5cf5cb22dbb49d50d3768ea

## Implemented
- Cycle 299: cycle 298 recovery CI 47613565158 passed both Linux jobs; Windows pending at inspection. Added fixed bounded FFprobe audio frame metadata capture, strict first-stream PCM selection, exact-grid timeline normalization, side-data/format rejection and executable fingerprint check. Six tests including optional native MOV and Matroska profiles. Isolated direct probe experiment confirmed grid distinction, not full harness acceptance. New CI pending. No worker activation, schema or authority change.

## Next
1. Verify recovery Windows and current CI; correct regressions first.
2. Exercise actual adapter on synthetic native fixtures; design scalable bounded frame enumeration and independently verified A/V origin, without weakening exact-grid or side-data safeguards.
3. Live resources, long-duration native acceptance, loaded runtime, native desktop/inference and production admission remain deferred.

NOT RELEASE READY.
