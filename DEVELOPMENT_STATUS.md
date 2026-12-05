# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 015705e7d745372131eac2c55ef1ae73de2ff745

## Implemented
- W035 schema 29 opt-in campaign schedules, validated timezone and overnight windows, durable UTC pacing, observed active task concurrency gate, deterministic preview, CLI and eight tests.
- W034 CI 47562929523 passed all four jobs; Linux Python 3.12: 520 discovered, 513 passed, seven skipped.

## Validation
- Current CI pending. Native IANA timezone availability, desktop scheduling, actual worker dispatch and hard per-campaign quotas remain D025. No automatic package install; manual work unaffected.

## Next
1. Verify schema 29 CI and correct regressions.
2. W036 workflow settings desktop.
