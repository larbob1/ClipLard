# Development status

Date: 2026-12-06
Version: 0.1.0-dev
Branch: main
Prior baseline: bb534e8986ff290a4cc9b7da16a617fed08158ef

## Implemented
- Cycle 303: cycle 302 Linux CI 47614525380 passed both jobs (1064 discovered, 1048 passed, 16 skips Linux 3.13), including composed timeline tests. Staged bounded exact rational CFR video-frame metadata review, zero origin, explicit durations, progressive I/P presentation, gap/overlap/duplicate/order/coverage checks and incremental fingerprint. Seven synthetic tests added; new CI pending. No native adapter, video continuity attestation, worker activation, schema or authority change.

## Next
1. Verify Python CI; correct regressions first.
2. Stage fixed bounded native video-frame metadata streaming adapter and synthetic native fixtures for the narrow supported CFR profile; independently establish cadence, time base and complete enumeration.
3. Edit-list semantics, VFR/reordered presentation, native long-duration acceptance, live resources, loaded runtime, native desktop/inference and production admission remain deferred.

NOT RELEASE READY.
