# Development roadmap

All milestones are planned until their acceptance evidence is recorded. No OpusClip or paid AI processing dependency.

| Version | Scope | Acceptance gate |
|---|---|---|
| 0.1.0 | Python foundation, desktop shell, logging, adapter contracts | CLI and desktop smoke tests on Linux and Windows |
| 0.2.0 | SQLite migrations, settings, backups | Restart persistence and migration/restore tests |
| 0.3.0 | Campaigns and configuration | Independent campaign policies |
| 0.4.0 | Discovery adapters, scheduling and history | Mock adapters and local discovery |
| 0.5.0 | YouTube metadata, podcast RSS, Twitch metadata, local and cloud folders | Authorized discovery and quota tests |
| 0.6.0 | Media acquisition, licenses, attribution, expiry, filtering | Unverified and revoked media blocked |
| 0.7.0 | Durable queue, leases, retries and recovery | Crash and duplicate-job tests |
| 0.8.0 | Local transcription and model manager | Timestamp accuracy, cache and GPU/CPU fallback |
| 0.9.0 | Highlight detection, hooks, speaker and standalone context | Evaluation on licensed fixtures |
| 0.10.0 | FFmpeg clipping and export | Valid audio/video output |
| 0.11.0 | Reframing, scene and speaker tracking | Vertical and multi-speaker fixtures |
| 0.12.0 | Animated captions, branding, audio and layouts | Caption timing and safe zones |
| 0.13.0 | Advanced local scoring, gameplay and visual analysis | Duplicate and context quality tests |
| 0.14.0 | Hardware detection, thermal limits, gaming/idle modes | Resource measurements on reference hardware |
| 0.15.0 | Clip library, timeline, thumbnails, review and quality checks | Manual corrections and re-render |
| 0.16.0 | Metadata, translation and fact checks | Grounded metadata and platform presets |
| 0.17.0 | Account OAuth, keyring and capabilities | Mock auth and token-redaction tests |
| 0.18.0 | YouTube publishing | Mock uploads, then authorized test account |
| 0.19.0 | Instagram and Facebook | Eligible account and official API validation |
| 0.20.0 | TikTok, Snapchat, other platforms and export fallback | Platform approval/consent gates |
| 0.21.0 | Scheduler, timezone, limits, reconciliation | Restart-safe scheduling and dry-run |
| 0.22.0 | Analytics and bounded statistical learning | Authorized metrics and export |
| 0.23.0 | Autonomous campaigns, tray, notifications | End-to-end mock run, explicit enablement |
| 0.24.0 | Reliability, accessibility, backups, installers | Linux/Windows smoke and endurance tests |
| 1.0.0 | Documented production release | All required release gates pass |

Advanced backlog: license-aware B-roll/music, thumbnails, subtitle translation, provider extensions, advanced analytics, optional remote workers and hardware support. Financial analytics is informational only; revenue and monetization are not guaranteed.

External blockers: reuse permissions, permitted media acquisition, approved publishing API access, account age/eligibility requirements, platform quotas, hardware validation. Use supported manual export where automation is unavailable.

## Current checkpoint

- [x] Initialize repository
- [x] Verify initial backend unit tests (3/3, Linux sandbox, Python 3.13.5; source and test Git blob hashes matched commit 25efa5c; Windows and Python 3.12 unverified)
- [ ] Build desktop shell and authenticated backend bridge
- [ ] Verify packaging, logging and smoke tests
- [ ] Select and add project license with owner approval

## Work-package traceability

See [FEATURE_TRACEABILITY.md](FEATURE_TRACEABILITY.md) for the 55-package scope mapping and [RELEASE_ACCEPTANCE.md](RELEASE_ACCEPTANCE.md) for commit-scoped evidence. Roadmap versions remain planned acceptance milestones, not releases. The original 379-entry feature registry is still outstanding (D006).
