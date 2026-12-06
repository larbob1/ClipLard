# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 86529f7d0b405ba3291df2920a6f3c38ade0e599

## Implemented
- Cycle 322: cycle 321 desktop CI 47619528531 passed; Python CI 47619528601 both Linux jobs passed (Linux 3.13: 1140 discovered, 1118 passed, 22 skipped; Windows pending at inspection). Explicit shared paginated campaign selector for scheduler/calendar/cost reviews, disambiguated names, current-page membership and reset on shared pagination or refresh. Calendar review pagination respects backend maximum. Eight isolated assertions added; new CI pending. No new commands, schema, permission or live execution.

## Next
1. Review cycle 322 CI and fix regressions first.
2. Extend explicit campaign selection to remaining suitable review forms and improve review navigation.
3. Native desktop/media acceptance, actual inference, hardware performance and production admission remain deferred.

NOT RELEASE READY.
