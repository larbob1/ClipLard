# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 46bd880c18cc9c311d780007976bcc45a958c5a5

## Implemented
- Cycle 351: cycle 350 Python CI 47626004669 both Linux jobs passed (1166 discovered, 1144 passed, 22 skipped on Linux 3.13); Windows pending at inspection. R001 recovery integration: exact prepared provenance reference, fixed bounded native route, strict response projection, app-scoped read-only lookup state, explicit recovery action and recorded draft inspection, manual acknowledgement. Matching is not a creation receipt; absence not failure proof. New isolated assertions and static route checks; CI pending. No schema or publication authority changes.

## Next
1. Verify cycle 351 Python/desktop CI and correct regressions first.
2. R002: audit existing offline publication slot reservation invariants and implement bounded read-only exact reservation preparation, followed by explicitly confirmed creation with stale-selection checks. No execution/retry.
3. Native acceptance and restart-durable recovery remain deferred; continue R003–R006 independently.

NOT RELEASE READY.
