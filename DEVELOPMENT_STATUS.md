# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 7c04cb78336e1219a50be5ec72870435a1f02ec6

## Implemented
- Cycle 311: cycle 310 Linux CI 47616666358 passed both jobs (1105 discovered, 1085 passed, 20 skips Linux 3.13); Windows pending at inspection. Staged pure bounded sample/chunk byte-layout review with exact mapping/count, fixed/variable sizes, 32/64-bit offsets, per-track nonoverlap and mdat containment; six synthetic tests. New CI pending. No native tool run, source integration, production worker or authority change.

## Next
1. Verify CI; correct regressions first.
2. Stage bounded direct sample-description/data-reference inspection and locate actual layout tables; add cross-track overlap checks before integration.
3. Full native fixture execution, loaded runtime, performance and production admission remain deferred.

NOT RELEASE READY.
