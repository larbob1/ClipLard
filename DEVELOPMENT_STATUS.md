# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 74ba654cdac41a13eae89cb4a0a084965c62c553

## Implemented
- Cycle 386: cycle 384 Python CI 47637516278 all four passed; desktop CI 47637516286 passed. R007 bounded existing-only desktop metadata inventory and retention preview CLI, reuses existing campaign listing and stale/shared retention calculations, strict exact identity projection (legacy CLI unchanged), stable page order and bounded response, provider/creator/search filters, strict cutoff, no descriptions or writes. Added three fixture regression methods including CLI, paused campaign scope, shared records, exact cutoff, long identity rejection and read-only database checks. New CI pending. No schema, native bridge, UI, deletion or publication changes.

## Next
1. Verify cycle 386 Python CI and correct regressions first.
2. R007 fixed native route and strict frontend inventory/retention contracts, scoped Discovery browse UI.
3. R008/R009 non-destructive clip timeline and short-caption editing.
4. Native build/IPC, actual model/media acceptance, original inventory, licensing and restart durability remain deferred.

NOT RELEASE READY.
