# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 3354c72ad63c004f0f97eccd9a62f25bae438bb9

## Implemented
- Local processing foundation through GPU profiles and export recovery.
- CPU/RAM/disk telemetry, optional NVIDIA utilization/VRAM query, deterministic resource admission, explicit activity signals and resources-check CLI.
- Discovery queue concurrency cap enforced under writer lock; jobs-work-once uses resource sample. Nine new tests; no migration.

## Validation
- CI 47546902361 passed four Linux/Windows Python 3.12/3.13 jobs: 161 discovered, 158 passed, three native skips.
- Current 170-test suite awaits CI. Native telemetry and GPU runtime not tested in this cycle.
- Admission is point-in-time and only enforced for the discovery worker CLI plus queue concurrency/mode checks; manual rendering/transcription/direct scans and other databases not governed. Gaming/idle signals not automatically detected. No resource reservation, continuous monitoring, or live cancellation.

## Next
1. Verify CI and resolve regressions.
2. Extend resource admission to durable processing workers and destination/temp volumes.
3. Add subject tracking data contracts and offline crop planning.
4. Continue segmented transcription, semantic highlights, feature registry, desktop and external provider work.

No downloads, live accounts or publishing.
