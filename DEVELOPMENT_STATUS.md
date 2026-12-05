# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 219a6e0b7ca074c65c402e3fe0033f96b4d2db8b

## Implemented
- Existing local campaign/discovery/queue, eligibility, transcription, candidate review, H.264/AAC render, vertical profiles and persistent clip library.
- Clip-relative SRT cues using complete segments or grouped actual word timestamps, coverage and overlap validation, plain-text sanitization and bounded UTF-8 output.
- Explicit captions-export CLI with integrity, permission and review recheck, exclusive no-overwrite export and returned provenance/digest. Nine new tests. No schema change.

## Validation
- CI 47545705718 passed all four Linux/Windows Python 3.12/3.13 jobs; logs confirm 131 discovered, 129 passed and two native tests skipped per job.
- New 140-test suite awaits CI. No local execution claimed.
- SRT only, no burned-in/animated captions, style editor, translation or caption sidecar database journal. Word grouping is not language-aware; partial un-timed segments omitted, long segments not wrapped. Same-filesystem hard links required. Native Python decoder integration, actual model inference and desktop remain unverified.
- Export reconciliation and source aspect ratio handling remain open.

## Next
1. Verify CI and resolve failures.
2. Implement explicit prepared-export reconciliation (no deletion or automatic adoption).
3. Add safe caption styling and burn-in render profile with provenance, plus local native integration evidence.
4. Continue subject tracking, segmented transcription, semantic highlights, resource controls, external providers, feature registry and desktop validation.

No real media rights granted, downloads, model inference or publishing.
