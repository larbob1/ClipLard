# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 3ebe8f6750de0428239d5c795759c43a8ee0ce4a

## Implemented
- Cycle 216: cycles 213 and 214 all four CI jobs passed; cycle 215 both Linux jobs passed, Windows pending. Added exact campaign/digest historical lookup using the lineage primary key, canonical manifest validation, explicit found/missing result and read-only existing-schema CLI. No migration or activity persistence. Added strict desktop lookup contract reusing historical item checks and exact digest comparison, plus CLI/contract regression fixtures for found, missing, cross-campaign isolation, revoked permission history, corruption and database preservation. Source verification only; CI and compiler execution pending. Missing is a point-in-time observation, not evidence an in-flight save failed. No IPC/UI lookup wiring yet, no production conversion.
- Prior cycle: explicitly confirmed desktop advisory save and uncertain receipt handling.

## Next
1. Verify CI and resolve failures.
2. Wire fixed read-only lookup IPC and explicit uncertain-save reconciliation button, compare historical item with original projection.
3. Audit downstream caption/edit/render lineage requirements; native validation and production conversion remain gated.

NOT RELEASE READY.
