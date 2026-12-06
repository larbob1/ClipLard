# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: a32d53bd265077c43a70ee25e31cea3ea35eeaae

## Implemented
- Cycle 312: cycle 311 Linux CI 47616897311 passed both jobs (1111 discovered, 1091 passed, 20 skips Linux 3.13), including large PCM arithmetic case. Added optional direct local stsd/dref checks and pure paired chunk-overlap reviewer; eight tests including optional native fixture. Actual isolated generated MOV box dump confirmed expected reference/sample entry structure; full native harness not executed. New CI pending. No worker activation, database migration or authority change.

## Next
1. Verify CI; correct regressions first.
2. Connect actual bounded stsz/stsc/stco/co64 capture and mdat intervals to paired layout review within direct MOV inspection; then integrate reference/layout evidence into combined source identity.
3. Full native fixture execution, codec payload semantics, loaded runtime, performance and production admission remain deferred.

NOT RELEASE READY.
