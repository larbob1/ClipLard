# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: a73b2218e86ea15086ae8f4f14b14945aa25e32e

## Implemented
- Cycle 367: cycle 366 desktop CI 47629887137 passed. R004 bounded read-only subtitle editor CLI, exact clip/language scope, verified source/export provenance, immutable source cue timings, validated current revision and deterministic manual preparation including canonical revision, SRT and plan digests. Added two synthetic regression methods. Desktop response capped at 60000 bytes (oversized snapshots use existing CLI); no write, approval, sidecar, inference, native bridge or schema change. New CI pending; R003 native acceptance remains deferred.

## Next
1. Verify cycle 367 Python CI and correct regressions first.
2. R004: confirmed save and separate exact approval with transaction fences and bounded receipts; then fixed native bridge and frontend editor.
3. Native acceptance and restart durability remain deferred; continue R005–R006 independently.

NOT RELEASE READY.
