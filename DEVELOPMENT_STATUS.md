# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: cd08ecee09e4c48dd9e84dd06983224037aade83

## Implemented
- Cycle 389: cycle 388 desktop CI 47638324373 passed; cycle 387 Python CI 47638109463 three jobs passed, Windows 3.12 pending at inspection.
- R008 desktop timeline open/prepare/confirmed save CLI, exact candidate/base/head reference fences, bounded decisions, current/stale head, bounded history and crop geometry, shared existing timeline append helper in caller-owned writer transaction, exact plan and receipt validation before commit. Added three synthetic fixture regressions including rollback, stale references, geometry, permission revocation and CLI. No rendering, source/approval mutation or schema change. New CI pending; native bridge/UI remain outstanding.

## Next
1. Verify cycle 389 Python CI and remaining cycle 387 Windows job; correct regressions first.
2. R008 fixed native IPC and strict TypeScript timeline snapshot/plan/receipt validation; cross-language digest parity.
3. Interactive trimming/keyframe editor, candidate selection, revision history and uncertain-save recovery.
4. Native build/IPC, actual inference, original inventory, licensing and restart durability remain deferred.

NOT RELEASE READY.
