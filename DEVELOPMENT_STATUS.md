# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 45b75aa0434673ff4aaa307762acb46f531f487b
Milestone: foundation; issue #1. Independent 0.2.0 storage work.

## Implemented
- Python CLI, local candidate discovery, SQLite metadata storage, rights invalidation.
- Versioned dashboard, Tauri/React shell, fixed native status bridge (native runtime unverified).
- Structured diagnostics, local/mock discovery adapters, preview-only mock publisher.
- Transactional schema v2 and persistent resource preferences.
- Database snapshot and trusted-backup restore CLI; destination must be new, original retained. Six new tests added, execution pending.
- Persistent deferred register and changelog.

## Validation
- GitHub Actions run 47541418554 at 2406d05637baa7b95dda8947838d5914332986cf completed successfully on Ubuntu and Windows, Python 3.12/3.13 (all four matrix jobs).
- Previous local 16/16 tests recorded. New backup tests await CI.
- Resource preferences are not enforced yet. Native desktop, automated backups and in-place restoration remain unfinished.

## Next
1. Verify new CI and fix failures.
2. Implement campaign models and independent configuration.
3. Add discovery schedule and persistent job queue.
4. Resolve native desktop gates and complete feature registry.

No accounts connected or live publishing enabled.
