# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: b575a4f4541d771dee35121d57b73dcb5f2926d0

## Implemented
- Cycle 320: cycle 319 desktop offline contract CI 47619014409 succeeded; Python CI 47619014380 both Linux jobs succeeded (1140 discovered, 1118 passed, 22 skipped on Linux 3.13; Windows pending at inspection). Added fixed, allowlisted desktop launch configuration reason codes, cross-checks against grouped states and launch detection, reason-specific guidance and explicit bridge-unavailable CLI fallback. Added isolated contract assertions for all supported reasons, inconsistent status and raw-path rejection. New CI pending. No changes to native launcher, IPC authority, database schema, installation or publication.

## Next
1. Verify cycle 320 Python and offline desktop contract CI; correct regressions first.
2. Advance independent onboarding and desktop usability work; retain fixed read-only bridge boundaries.
3. Native media/desktop acceptance, actual inference, hardware performance and production admission remain deferred.

NOT RELEASE READY.
