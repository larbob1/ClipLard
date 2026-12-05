# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 30ba1a84caa3e3197a6b623af9a56cd896764673

## Implemented
- Existing local discovery, eligibility, transcription, rendering, captioning and resource policies.
- Schema v12 media reservations shared with discovery claims. CLI inspection, transcription and rendering use resource admission across data/temp/destination volumes; explicit interrupted-slot recovery.
- Anonymous subject observation contracts and bounded offline 9:16 crop planner; no detector or render connection.
- Ten new synthetic regression tests and migration/backup updates.

## Validation
- CI 47547160090 passed four Linux/Windows Python 3.12/3.13 jobs: 170 discovered, 167 passed, three native skips per job.
- Current 180-test suite awaits CI. No local execution claimed.
- Reservations do not expire automatically; manual clear only when worker and children are stopped. No process identity proof, continuous resource checks, cancellation or cross-database cap. GPU requests require telemetry even with fallback enabled. Direct backend calls and direct scans not governed. Stop old workers before migration.
- Actual detector, tracking/render integration, real model inference, GPU benchmarks and desktop validation remain open.

## Next
1. Verify CI and fix regressions.
2. Add optional local detector adapter and verified-frame sampling.
3. Connect crop plans to rendering with provenance and native validation.
4. Continue durable media jobs, segmented transcription, resource monitoring, feature registry and desktop.

No real media rights granted, downloads or publishing.
