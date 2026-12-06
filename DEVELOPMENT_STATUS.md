# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: a6588d5addf6fb5202a95651006639c629b85cf5

## Implemented
- Cycle 372: cycle 371 desktop CI 47630958384 passed. Found and corrected R004 shared stdin reader rejecting the 32768-byte subtitle route limit; existing per-command limits unchanged, new valid CLI four-mode roundtrip and bounded stream regressions. R005 staged existing-database-only scoped transcript/complete long-run timing quality CLI, reusing validated loaders and timing diagnostics, bounded indicators, explicit thresholds, simulated labeling and no speech text/paths in the report. Added actual short-transcript CLI/permission regression and synthetic long projection test (not full merge integration). CI pending; no native route, schema, inference or publication changes.

## Next
1. Verify cycle 372 Python CI and correct regressions first.
2. R005: fixed native route, strict quality summary contract and scoped transcript/run selection, then desktop review panel.
3. Native acceptance and restart durability remain deferred; continue R006 independently.

NOT RELEASE READY.
