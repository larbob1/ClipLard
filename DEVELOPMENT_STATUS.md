# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 2253b21f42ad784ca805294a297f8a4394ebd9de

## Implemented
- Cycle 271: cycle 270 Python CI 47607077853 both Linux jobs passed (946 tests, 936 passed, ten skipped on Linux 3.13), including both new coordinate tests; Windows pending at inspection. Integrated pure coordinate preparation into read-only exact conversion snapshot. Versioned review to schema 2 / advisory-conversion-review-v2, binds coordinate manifest digest, caption time basis and arithmetic checked flag. Desktop reconstructs canonical manifest independently and verifies both hashes; displays arithmetic evidence without native seek claims. Expanded Python and runtime assertions for old-format rejection, rehashed mismatch and generation drift. New CI pending. Database schema 44 and 63 IPC routes unchanged. No production adapter integration, authorization, media execution or user data access.

## Next
1. Verify new Python and desktop runtime CI; correct regressions.
2. Design separate production admission contract with exact provenance, current permission, media duration and explicit authorization requirements; keep advisory/simulated results ineligible. Implement pure fail-closed validation only where evidence semantics are available.
3. Real compiler/React/Tauri checks, native media validation, production authorization and rendering integration remain deferred.

NOT RELEASE READY.
