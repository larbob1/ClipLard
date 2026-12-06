# Development status

Date: 2026-12-06
Version: 0.1.0-dev
Branch: main
Prior baseline: 07d4b5c57d13b6e52ac635d96d9f0c83eb7cb31a

## Implemented
- Cycle 305: cycle 304 Linux CI 47614979686 passed both jobs (1077 discovered, 1060 passed, 17 skips Linux 3.13). Combined source-bound A/V metadata schema 2 now binds video stream time base, exact frame coverage and fingerprint alongside audio and header identities. Corrected actual FFprobe 7.1.5 omitted field_order header case with strict per-frame presentation validation. Three additional tests; new CI pending. Native command experiment only, no full native harness execution. No worker activation, schema migration or authority change.

## Next
1. Verify Python CI; resolve regressions first.
2. Execute actual native fixture harness when available; stage bounded MOV edit-list inspection and explicit supported/unsupported semantics before any production review.
3. Long-duration native acceptance, broader formats, live resources, loaded runtime, native desktop/inference and production admission remain deferred.

NOT RELEASE READY.
