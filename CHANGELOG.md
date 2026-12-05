# Changelog

## Unreleased (0.1.0-dev)
- Initialized repository, Python CLI, local discovery and SQLite metadata storage.
- Added initial regression tests and roadmap.
- Added unvalidated Tauri/React desktop shell with fourteen navigation views and explicit disconnected state.
- Added persistent deferred-work and development-status documents.
- Added versioned source-count dashboard contract, two unit tests and a fixed native status bridge; desktop integration unverified.
- Added allowlisted JSON diagnostics on stderr, local and mock discovery adapters, preview-only mock publishing contract, and six regression tests.
- Added transactional database schema version 2, legacy record preservation, typed resource preferences and five regression tests.
- Added SQLite snapshot backup, trusted-backup restoration to a new directory, CLI commands, and six regression tests.
- Added schema v3, persistent campaign preferences, create/list/edit/duplicate/pause/resume commands, safe manual and paused defaults, and seven regression tests.
- Added schema v4, campaign-specific local discovery sources, filename filters, explicit discovery scheduling ticks, persistent history and six new regression tests.
- Added schema v5, persistent local discovery jobs, priority claims, lease recovery, retry limits, queued cancellation, worker command and nine regression tests.
- Added worker lease renewal, bounded metadata batches outside traversal, policy checks between batches, direct/queued scan exclusion and five regression tests.
- Added dashboard status contract v2 with real local discovery job state counts, desktop source integration, metadata-only provider/filter contracts, and six additional regression tests.
- Added bounded offline YouTube video-resource and video RSS parsers, schema v6 external metadata storage, campaign associations and seven regression tests.
- Added offline metadata import/list CLI, non-destructive retention preview, schema v7 local processing permissions with fingerprint, expiry and revocation, and five regression tests.
- Added explicit reviewed-permission CLI, bounded verified media snapshots and seven synthetic regression tests.
- Added local FFprobe inspection, bounded temporary FFmpeg PCM extraction interface, permission recheck, media inspection CLI and eight regression tests.
- Added schema v8, timestamped transcript contracts, labelled fixture transcriber, verified local transcription orchestration and eight regression tests.
- Added optional local Faster-Whisper adapter, explicit inference CLI, CPU/CUDA configuration, local asset validation and six mocked regression tests.
- Added validated transcript retrieval, production provenance and current permission checks, deterministic highlight preview CLI, and nine regression tests.
- Added schema v9, persistent fingerprint-bound clip candidates, explicit review commands, exact-window deduplication and seven regression tests.
- Added approved-candidate H.264/AAC MP4 rendering, codec/duration/decoding validation, exclusive output export, and eight renderer tests including conditional native synthetic smoke.
- Added schema v10 persistent rendered clip library, prepared/exported/failed journal, output integrity and eligibility checks, listing and verification CLI, and six regression tests.
- Added fixed 1080x1920 center-crop and letterbox render profiles, vertical QC, profile provenance and five regression tests including conditional native integration.
- Added clip-relative segment/word-group SRT captions, safe no-overwrite sidecar export, final eligibility checks and nine regression tests.
- Added fixed outline/box vertical burned-in caption profiles, bounded ASS encoding, private two-pass rendering and seven regression tests.
- Added schema v11, persisted ASS caption digest, fenced export ownership leases and explicit prepared-export reconciliation, plus six regression tests.
