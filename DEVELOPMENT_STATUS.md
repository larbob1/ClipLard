# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 8b349002814978d803a5305d8d1d245a42f106e3
Milestone: foundation; issue #1.

## Implemented
- Python CLI, local candidate discovery, SQLite metadata storage and rights invalidation.
- Versioned dashboard status; Tauri/React shell and fixed native status bridge (desktop runtime unverified).
- Structured JSON diagnostic events on stderr with UTC timestamps and strict field allowlists. No raw paths, credentials or exception strings in these events. CLI stdout remains machine-readable.
- Discovery provider protocol, local adapter integrated into CLI, and mock discovery adapter. No external source acquisition.
- Publishing preview protocol and mock provider; deterministic simulated results, no file or network access, no publish method.
- Persistent deferred register and changelog.

## Validation
- Full Python suite passed 11/11 in Linux sandbox, Python 3.13.5, using reconstructed files. Command: python -m unittest discover -s tests -v. All ten Python source/test files matched Git blob hashes at 2b0256cfdfe6866d38288a7c4a6396a85465912d.
- Native frontend, Rust, and desktop GUI remain unverified. No live accounts accessed.
- Structured events are emitted to stderr only; persistent log storage, rotation, GUI display and general application logging are future work.

## Next tasks
1. Set up safe Python CI on Linux/Windows; validate Python 3.12 and record actual results.
2. Implement persistent settings and schema migrations; preserve outstanding foundation gates.
3. Generate desktop dependency locks, validate native bridge and dashboard when toolchain available.
4. Create complete feature registry and trace acceptance evidence.
5. Complete setup, packaging and release gates before marking milestone done.

See DEFERRED.md and ROADMAP.md.
