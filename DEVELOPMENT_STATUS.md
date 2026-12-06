# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 08cffd890c39d173a338799de01dfdc64985dd88

## Implemented
- Cycle 390: cycle 387 Python CI 47638109463 all four passed; cycle 389 Python CI 47638539864 both Linux jobs passed, Windows pending at inspection.
- R008 fixed bounded native timeline route, strict frontend request, range, crop geometry, current/stale head, history, plan and confirmed receipt validation; independent canonical revision/plan digest checks in backend wrapper. Added isolated contract tests and updated exact route inventory. New CI pending; full strict compiler/native acceptance unverified. Python-generated golden parity fixtures still outstanding. No schema, source mutation, rendering or publication change.

## Next
1. Verify cycle 390 desktop/Python CI and remaining Windows cycle 389 jobs; correct regressions first.
2. R008 interactive trim/keyframe controls, schematic timeline and geometry visualization, candidate selection and history; app-owned confirmed write guard.
3. R008 read-only uncertain-save recovery; R013 Python-generated digest parity fixtures.
4. Native build/IPC, real media/AI acceptance, original inventory, licensing and restart durability remain deferred.

NOT RELEASE READY.
