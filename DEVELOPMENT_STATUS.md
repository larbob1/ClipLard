# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 8d05ac218572f86b6ccc567e230450ea838dd6b9

## Implemented
- Cycle 323: cycle 322 desktop CI 47619715277 and both Linux Python CI 47619715288 jobs passed; Windows pending at inspection. Cycle 321 Python matrix passed all four jobs. Extended shared campaign selection to offline draft and clip revision/export reviews, explicit scoped target validation, clearing dependent identifiers and revision references, duplicate-submit lock for draft previews and visible review identity. Eight additional pure assertions added; new CI pending. No new IPC, schema, live execution or permission changes.

## Next
1. Review cycle 323 CI and fix regressions first.
2. Improve synthetic analytics comparison selection without restricting comparison to campaigns on the same page.
3. Native desktop/media acceptance, actual inference, hardware performance and production admission remain deferred.

NOT RELEASE READY.
