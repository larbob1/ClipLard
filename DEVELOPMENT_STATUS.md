# Development status

Date: 2026-12-06
Version: 0.1.0-dev
Branch: main
Prior baseline: 31e0c9b0b0fd0e4100848420b48fc0c7cc22e326

## Implemented
- Cycle 292: cycle 291 Linux CI 47611918950 passed both jobs (1002 tests, 989 passed, 13 skips Linux 3.13; native timing skipped). Added bounded immutable sequential PCM prototype (600-second cap), exact EOF length and absolute slice checks, four unit tests and optional native repeat-decode/slice comparison. Direct isolated FFmpeg 7.1.5 experiment matched all 20 windows across four timing profiles, with repeat-equal full buffers and zero checked interior error. New CI pending. No worker activation, schema change, native attestation or production authority.

## Next
1. Verify Python CI and optional native outcomes.
2. Design bounded long-source sequential PCM storage or streaming with explicit byte budget, cleanup, ownership and permission fences; stage isolated synthetic tests before any worker integration.
3. Loaded-runtime capture, source timeline continuity, strict compiler/React/Tauri checks, native inference and media acceptance, production admission and rendering remain deferred.

NOT RELEASE READY.
