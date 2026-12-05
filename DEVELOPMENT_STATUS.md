# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 95cff3d54847cda4db2cd8330db34df133b9ae0e

## Implemented
- W015 fixture-only semantic ranking comparison, transcript segment evidence references, normalized integer weights, stable tie breaks, and deterministic whole-batch heuristic fallback. Six regression tests, no schema changes.
- W014 CI verified.

## Validation
- CI 47557101219 succeeded on all four Linux/Windows Python 3.12/3.13 configurations. Linux 3.12 log confirms 372 discovered, 368 passed and four skips.
- W015 tests added; current CI not yet observed.
- No actual Ollama request, model downloads, production scoring, semantic candidate generation, or publishing. D014 remains open. Existing heuristic selection is unchanged; comparison reranks the already selected windows.

## Next
1. Verify CI, correct regressions.
2. W016 highlight context quality.
3. Continue independent backlog.
