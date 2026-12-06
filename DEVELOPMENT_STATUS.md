# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: b9dcd0cdd228be7419404489b2c73c06702d1a52

## Implemented
- Cycle 357: cycle 356 desktop offline CI 47627622988 passed; both Linux Python jobs in 47627623011 passed, Windows pending at inspection. Cycle 355 Python matrix 47627368209 completed successfully. R002 adds exact read-only attempt detail CLI, single transaction shared historical reservation lookup, canonical draft and exact slot scope, bounded validated attempt history without idempotency keys, explicit clock regression and reconciliation observation only. Two regression methods added; new CI pending. No schema, native IPC, dispatch, reconciliation or retry authority changes.

## Next
1. Verify cycle 357 Python CI and correct regressions first.
2. R002: fixed native bridge and strict frontend attempt-detail projection, then selection-bound UI.
3. Native acceptance and restart durability remain deferred; continue R003–R006 independently.

NOT RELEASE READY.
