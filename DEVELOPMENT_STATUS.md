# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: c7ea24188480dc4265faeac6ca532ab9d12d4759

## Implemented
- Cycle 391: cycle 389 Python CI 47638539864 all four passed; cycle 390 desktop CI 47638908792 passed; both Linux jobs in Python CI 47638908770 passed, Windows pending at inspection.
- R008 Clips timeline editor with explicit approved candidate selection or manual scoped ID, exact numeric trims, schematic timeline and crop geometry, bounded trim-relative keyframe editing, history references, separate preparation/confirmation and app-owned pending/verified/uncertain save guard. Added pure decision, scope and session assertions. Uncertain state remains blocked until recovery implementation; not restart durable. No native playback, render, schema or publication changes. New CI pending; full native and compiler acceptance unverified.

## Next
1. Verify cycle 391 desktop CI and cycle 390 Windows jobs; correct regressions first.
2. R008 read-only recorded revision recovery and explicit acknowledgement; no automatic retry or causality claim.
3. R013 Python-generated digest parity fixtures; R009 caption editor.
4. Existing native build, real model/media, original inventory, licensing and restart durability gates remain deferred.

NOT RELEASE READY.
