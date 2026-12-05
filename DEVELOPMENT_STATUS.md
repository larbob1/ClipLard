# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 058732c63018cf042c4ef3566ebc980a05a001ea

## Implemented
- Cycle 130 (F007): existing-schema read-only timeline render preflight for exact latest saved revision/hash, current approved candidate/permission/source bytes, trim bounds, crop geometry and fixed profile compatibility. Deterministic review fingerprint binds inputs but cannot authorize a worker. Four new fixture regression methods cover trim/profile binding, crop tampering, stale/revoked/cross-campaign state and no initialization/mutation. Native geometry, caption alignment, manual keyframe render semantics and actual timeline worker remain deferred. CI pending.
- F006 corrective CI 47574722317: tests (windows-latest, 3.13): in_progress; tests (windows-latest, 3.12): in_progress; tests (ubuntu-latest, 3.13): success; tests (ubuntu-latest, 3.12): success.

## Validation
- Four new fixture regression methods pending CI. No native render, worker execution, schema or IPC change.

## Next
1. Verify F006/F007 CI; resolve regressions.
2. F008 caption and branding compatibility.
3. F009 export QC and lineage summaries.
