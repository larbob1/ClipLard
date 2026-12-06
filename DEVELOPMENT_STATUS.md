# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 2498e00b726deb81fb4eb10ba7236548fdf61b9d

## Implemented
- Cycle 364: cycle 363 desktop CI 47629268598 passed; cycle 362 Python CI 47628997993 all four passed. R003 backend read-only metadata history (five revisions per page, capped 1000, digest/canonical payload/timestamp checks and neighboring chronology) and deterministic exact cue suggestions, both scoped to existing editor base/head. Existing suggestion CLI uses same pure helper. Added two synthetic regression methods. New CI pending. No native routing for new modes yet; no writes, schema or publication authority changes.

## Next
1. Verify cycle 364 Python CI and correct regressions first.
2. R003: extend fixed desktop route and strict frontend contracts for history/suggestions, then integrate explicit copy-to-manual-edit and candidate selection convenience.
3. Native acceptance and restart durability remain deferred; continue R004–R006 independently.

NOT RELEASE READY.
