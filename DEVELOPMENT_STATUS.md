# Development status

Date: 2026-12-06
Version: 0.1.0-dev
Branch: main
Prior baseline: be38fb2355dc36f64baf8624df2ed6bfbd73f911

## Implemented
- Cycle 289: cycle 288 Python CI 47611185974 passed both Linux jobs (988 discovered, 978 passed, ten skips Linux 3.13); Windows pending at inspection. Added deterministic synthetic lossless PCM Matroska fixture, bounded sequential decode and six production-path window comparisons, explicit unavailable/failure/mismatch results, and five regression tests including optional native test. Direct isolated FFmpeg command experiment matched six windows; new repository CI pending. Schema 45 unchanged; no trusted native attestation, user data access or production admission.

## Next
1. Verify Python CI; resolve regressions, distinguish actual native passes and skips.
2. Expand fixture matrix to additional lossless/container timing profiles and explicit unsupported outcomes; avoid relaxing exact comparison or generalizing fixture results.
3. Platform-specific loaded runtime capture design, strict compiler/React/Tauri checks, native inference and media acceptance, production admission and rendering remain deferred.

NOT RELEASE READY.
