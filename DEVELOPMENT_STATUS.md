# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 3923737a9f0c5030c0aca2f406f7f4d840e645e1

## Implemented
- Cycle 368: cycle 367 Python CI 47630094113 both Linux jobs passed; Windows pending at inspection. R004 explicitly confirmed save and separate exact approval, existing-schema immediate transactions, source/export/base/head/approval revalidation and bounded full-receipt rollback, including stale plan and repeated operation rejection. Two synthetic regression methods added. CI pending. No schema, native route, sidecar generation or publication authority change.

## Next
1. Verify cycle 368 Python CI and correct regressions first.
2. R004: fixed native bridge and strict frontend request/response contract, canonical revision/plan and timing verification, then editor UI and uncertain-write handling.
3. Native acceptance and restart durability remain deferred; continue R005–R006 independently.

NOT RELEASE READY.
