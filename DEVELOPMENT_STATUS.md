# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 6012e909774f469dba4d60a2063dfe77f91a1eb6

## Implemented
- Cycle 377: cycle 375 Python CI 47631845487 all four passed, cycle 376 desktop CI 47632072952 passed, both Linux jobs in 47632072930 passed; Windows pending at inspection. R005 added actual recorded synthetic-window merge-to-inventory-and-quality CLI regression, deterministic journal digest/coverage/word indicators, incomplete run and cross-campaign refusal, unchanged database and no transcript text exposure, revoked permission, tampered window and changed source rejection. Only the audio provider is mocked; no model inference, native runtime or actual speech accuracy checked. New Python CI pending. R006 audit found existing offline_import.import_file directly applies metadata; separate preview/confirmation is required.

## Next
1. Verify cycle 377 Python CI and correct regressions first.
2. R006: inspect metadata parser/store, campaign filter contracts and bounded local-file rules; implement deterministic read-only import preview and confirmed apply plan, no media acquisition or permission grant.
3. Native acceptance and restart durability remain deferred.

NOT RELEASE READY.
