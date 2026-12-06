# Development status

Date: 2026-12-06
Version: 0.1.0-dev
Branch: main
Prior baseline: 4171dc76175e696d9b8f61ff69c777298ae33d1d

## Implemented
- Cycle 290: cycle 289 Python CI 47611405550 passed both Linux jobs (993 discovered, 982 passed, eleven skips Linux 3.13; native FFmpeg unavailable). Expanded fixed lossless fixture profiles to Matroska/PCM, Matroska/FLAC, MOV/PCM, AVI/PCM; added profile/unsupported/drift tests and optional native profile subtests. Direct isolated FFmpeg 7.1.5 experiment matched 18/18 windows across three added profiles, not full harness execution or owner acceptance. New CI pending. Schema 45 unchanged; no production admission or trusted native attestation.

## Next
1. Verify Python CI, distinguish native passes and skips.
2. Establish explicit timeline-origin and resampling validation boundaries with independent synthetic references and unsupported outcomes; do not alter production extraction assumptions without measured evidence.
3. Platform-specific loaded runtime capture design, strict compiler/React/Tauri checks, native inference and media acceptance, production admission and rendering remain deferred.

NOT RELEASE READY.
