# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 2861ddfc5eb7b12b1acb0657a070b783e13edb3c

## Implemented
- Existing database, campaign, discovery, queue, metadata and verified-input foundations; unverified desktop shell.
- Trusted local executable paths, fixed FFprobe inspection command, duration/dimensions/frame rate/audio metadata validation, permission-gated media-inspect CLI.
- Internal temporary FFmpeg PCM extraction, 16 kHz mono, up to first 600 seconds. No transcription worker or persistent output.
- Eight mocked/synthetic regression tests.

## Validation
- Prior CI 47543600858 passed all four Linux/Windows Python 3.12/3.13 jobs (74 tests).
- Current 82-test suite awaits CI; native Python integration not yet verified. Executed matching FFprobe and FFmpeg argument sequences directly on synthetic 2-second MP4 using Linux FFmpeg 7.1.5: 160x90, 25 FPS, 2.0 seconds, audio stream present; one-second PCM extraction emitted 32000 bytes. This is a command-level smoke check, not an end-to-end Python or Windows integration test.
- Decoder restrictions are not OS sandboxing. Output length is checked after capture; resource isolation and full-length segmented audio processing remain open. No model download or real publishing.

## Next
1. Verify CI and run synthetic native FFmpeg smoke checks where installed.
2. Add local transcription data contracts and fixture provider.
3. Integrate verified media/audio with transcription and permission recheck; persistent transcript storage.
4. Complete native desktop gates, scheduler and external provider work.
