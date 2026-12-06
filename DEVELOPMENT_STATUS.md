# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 945420373e800d8e139fa19a28b285a56e727273

## Implemented
- Cycle 361: cycle 359 Python CI 47628357260 all four passed; cycle 360 Python CI 47628570639 both Linux jobs passed, Windows pending at inspection. R003 adds explicit confirmed manual revision save and separate current-head approval through existing-schema write transactions, exact preparation digest/base/head/approval revalidation, rejection of already approved revisions and stale repeated saves. Two synthetic regression methods added; CI pending. No schema, IPC, publication draft mutation or permission changes.

## Next
1. Verify cycle 361 Python CI and correct regressions first.
2. R003: fixed native bridge and strict frontend request/response contract with canonical digest validation, then selection-bound editor UI.
3. Native acceptance and restart durability remain deferred; continue R004–R006 independently.

NOT RELEASE READY.
