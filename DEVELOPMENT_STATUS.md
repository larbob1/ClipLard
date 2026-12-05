# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 2a8a0b4c1d7f52a0479e30a6ced28ff081411714

## Implemented
- Cycle 128 (F006): read-only existing-schema long-transcription readiness CLI, bounded window geometry and PCM/temp estimates, recorded permission/source status, preference digest, optional explicit model asset hash, package/PATH detection and advisory caller memory/resource admission. Five fixture regression methods. CLI uses unknown resource sample (no native tool/process launch); no model import/load, media hash/probe, production cache identity, worker reservation or launch authorization. Native validation and production long-worker integration remain D009/D013. CI pending.
- F005 CI 47574272480: tests (ubuntu-latest, 3.12): success; tests (windows-latest, 3.12): success; tests (ubuntu-latest, 3.13): success; tests (windows-latest, 3.13): in_progress.

## Validation
- Five new Python regression methods pending CI. No native execution, no actual model/media processing or user database access.

## Next
1. Verify CI and correct regressions.
2. F007 timeline revision render preflight.
3. F008 caption and branding compatibility.
