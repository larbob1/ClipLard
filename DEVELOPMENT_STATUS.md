# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 12c726936a67bc303dd1d92f5854f4ca2e0a6cdf

## Implemented
- Cycle 333: cycle 332 desktop CI 47621659632 and both Linux Python CI 47621659679 jobs passed; Windows pending at inspection. Cycle 331 Python matrix all four passed. Calendar reservation rows can explicitly open a pinned offline draft preview with matching campaign/draft/platform, existing inline focus handling and reset on calendar scope change. Invalid rows cannot open previews. Ten pure assertions added; new CI pending. No new IPC, database schema, permission or publication authority.

## Next
1. Verify cycle 333 desktop CI; fix regressions first.
2. Audit remaining offline publication review workflows, particularly metadata and translation revision compatibility.
3. Native desktop/media acceptance, inference and production admission remain deferred.

NOT RELEASE READY.
