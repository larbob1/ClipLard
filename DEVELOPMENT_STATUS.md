# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 2360c448b57f093ec24b91a6969e8c44160ade7f

## Implemented
- Existing local discovery, eligibility, transcription, highlight, review, CPU rendering, vertical profiles, caption burn-in and clip library.
- Schema v11 persistent ASS digest, export token/deadline and reconciliation timestamp. New worker link operation fenced under writer lock. Explicit adoption of matching eligible prepared output or abandonment of missing output after lease expiry, no file changes.
- Six new tests and backup validation.

## Validation
- CI 47546314551 passed four Linux/Windows Python 3.12/3.13 jobs: 147 discovered, 144 passed and three native tests skipped per job.
- Current suite 153 tests awaits CI. No local execution claimed this cycle.
- Stop old processes before migration/recovery. Legacy rows lack lease/digest; explicit stopped-worker confirmation required. Changed or unreadable files remain reserved; no automatic deletion/adoption. SRT sidecar journal outstanding. Five-minute export lease begins after render QC; slow final hash or scheduling may cause fail-closed expiry.
- Actual local model inference, native Python FFmpeg integration, desktop and publishing remain unverified.

## Next
1. Verify CI and native skip status.
2. Add hardware capability inspection and NVENC selection with safe CPU default, no dependency install.
3. Continue subject tracking contracts, segmented transcription, animated captions, scheduler/resource controls and feature registry.

No real media permissions granted, downloads, actual inference or publishing.
