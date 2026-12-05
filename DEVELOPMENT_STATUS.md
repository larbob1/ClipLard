# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: f0250503ac8511c9934e83fb1f90783c8c2ad278
Milestone: foundation; issue #1. Independent 0.2.0 storage work started.

## Implemented
- Python CLI, local candidate discovery, SQLite metadata storage, rights invalidation.
- Versioned dashboard contract, Tauri/React shell and fixed native status bridge (desktop runtime unverified).
- Allowlisted JSON diagnostics, discovery adapter protocol and local/mock adapters, preview-only mock publisher.
- Transactional SQLite migrations from unversioned schema through v2; preserves legacy records and refuses newer versions.
- Persistent, validated non-secret resource preferences, CLI read/write; live publishing cannot be enabled through preferences.
- Persistent deferred register and changelog.

## Validation
- Full Python suite passed 16/16 on Linux / Python 3.13.5, command: python -m unittest discover -s tests -v. Source hashes verified against the implementation tree before committing.
- Native frontend, Rust, desktop GUI, Windows and Python 3.12 validation outstanding.
- Resource preferences are stored, not enforced. Backup/restore, desktop settings UI and persistent log storage are not implemented.
- CI workflow configured on Linux/Windows × Python 3.12/3.13 at 2406d05637baa7b95dda8947838d5914332986cf. No completed CI results verified yet.

## Next tasks
1. Inspect cross-platform Python CI outcomes; fix failures and record observed results.
2. Implement SQLite backup/restore and settings tests; preserve outstanding foundation gates.
3. Add campaign models, independent configuration and discovery schedule.
4. Resolve native desktop toolchain and lockfiles; complete feature registry.

See DEFERRED.md and ROADMAP.md. No live accounts accessed.
