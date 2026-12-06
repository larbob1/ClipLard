# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 4b0a4509dbacf10ba66ae0bf96bff03fbcdba1c6

## Implemented
- Cycle 382: cycle 380 Python CI 47633898895 all four passed; cycle 381 push workflows not visible at inspection. R006 Discovery form with manual local file path, format and filter selection, exact preview table, shared metadata update disclosure, separate confirmation, invalidation on edit/page/navigation, app-owned pending/verified/uncertain guard and verified receipt acknowledgement. Added pure selection/session assertions. Uncertain state intentionally cannot be dismissed until read-only recovery is available; guard not restart durable. No new native dialog, schema, media acquisition, rights grant or publication changes. New CI pending, native and full compiler acceptance unverified.

## Next
1. Verify cycle 381/382 CI; correct regressions first.
2. R006 scoped read-only recorded metadata reconciliation using bounded retained references; explicit acknowledgement, never infer write causality or retry automatically.
3. Native build/IPC, actual model/media acceptance and restart durability remain deferred.

NOT RELEASE READY.
