# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 5f0534598a7e5dabba39affe4e5e077827158afa

## Implemented
- Cycle 346: cycle 345 Python CI 47624640764 both Linux jobs passed (1160 discovered, 1138 passed, 22 skipped on Linux 3.13); Windows pending at inspection. R001 adds bounded read-only campaign-scoped exported clip inventory, 25 per page, deterministic ordering and explicit 10000-record browsing cap/truncation. Recorded identity, output digest, size, duration and geometry/profile only; no file paths or media checks. Three fixture tests and bounded CLI guard; new CI pending. No new schema or publication authority.

## Next
1. Verify cycle 346 Python CI and correct regressions first.
2. R001: bind selected recorded export digest and fixture account revision to preparation, add strict desktop inventory/preparation/creation contracts and bounded native bridge.
3. R001: explicit desktop confirmation UI. Native acceptance remains deferred.

NOT RELEASE READY.
