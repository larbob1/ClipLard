# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 2e8720c5f95eba9509286c774fa004ee8028b93e

## Implemented
- Cycle 347: cycle 345 full Python matrix passed; cycle 346 Python CI 47624895340 both Linux jobs passed, Windows pending at inspection. R001 adds recorded export digest/account revision/platform fencing to desktop prepare/create, two fixed bounded native routes and strict frontend inventory/plan/receipt validation with independently computed canonical metadata SHA-256. Isolated tests and extended Python fixtures; new CI pending. UI not exposed, native/Web Crypto runtime unverified. No schema or publication authority changes.

## Next
1. Verify cycle 347 Python and desktop CI, correct regressions first.
2. R001: explicit desktop creation interface, with campaign-scoped export pages, mock account selection, metadata entry, preparation and separate confirmation; clear stale plans and handle uncertain receipt by refreshing inventory, never automatically retry.
3. Native acceptance remains deferred; continue R002–R006 independently.

NOT RELEASE READY.
