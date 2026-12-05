# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: b74abee30f8e10af1284df4421e5e0286fef9433

## Implemented
- W021 partial: schema 22 durable explicit crop-generation task API, pinned model bytes and permission digest, resource slot ownership, atomic plan/completion, cancel/retry and confirmed stopped-worker recovery. Seven tests plus migration fixture updates.
- W021 existing-plan CI 47558622969 passed all four jobs; Linux Python 3.12: 415 discovered, 411 passed, four skips.

## Validation
- Current CI pending. Mock preview and synthetic asset tests only. No actual model inference, hardware or native rendering validation.
- Automatic generation dispatch, CLI and desktop controls remain D016; existing-plan automatic rendering is available.

## Next
1. Verify schema 22 CI and fix regressions.
2. Finish W021 automatic campaign generation policy, dispatch and CLI, then W022 layouts.
