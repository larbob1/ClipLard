# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 3543a9decfb8ab713a481d510a940c2caa0cf614

## Implemented
- Cycle 358: cycle 356 Python CI 47627623011 all four jobs passed, desktop 47627622988 passed; cycle 357 Python CI 47627882661 both Linux jobs passed, Windows pending at inspection. R002 fixed native attempt-detail route and strict TypeScript response projection validate exact reservation reference/slot/timezone, at most three ordered attempts, cooldown and clock/reconciliation consistency, no execution authority. Added isolated contract assertions and updated static routing inventory; new CI pending. No schema, native runtime or publication authority changes.

## Next
1. Verify cycle 358 Python/desktop CI and correct regressions first.
2. R002: selection-bound Publishing UI for exact recorded attempt history, distinguish unavailable results, no dispatch or retry controls.
3. Native acceptance and restart durability remain deferred; continue R003–R006 independently.

NOT RELEASE READY.
