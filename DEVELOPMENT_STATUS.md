# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: e3c79b57eb904fc44fabf112ab4ab6be2698928d

## Implemented
- Dynamic crop plan foundation, CPU outline/box caption variants and three matching NVENC profiles with explicit preflight fallback. Both crop and caption digests retained.
- Dynamic source square-pixel/unrotated guard, stream metadata timing QC, five additional regression tests.
- Actual Linux FFmpeg 7.1.5 command smoke: synthetic 6s red/blue landscape source, 57,600 grayscale sample bytes, 4s moving 1080x1920 H264/AAC output; early RGB 255,0,0, late 2,0,255; starts both 0s, durations video 3.960s/audio 4.000s, full decode passed. Not full Python integration or perceptual sync evidence.

## Validation
- CI 47548020481 passed four matrix jobs: 192 discovered, 189 passed, three native skips per job.
- Current 197-test suite awaits CI, four conditional native tests. Real OpenCV/Whisper/NVENC and native desktop outstanding.
- Dynamic rejects rotated/non-square geometry; timestamps remain requested seeks. Two-pass captions and CPU filtering remain costly. Timing checks use metadata, not lip-sync. No durable media queue.

## Next
1. Verify CI, fix regressions and run native integration where tools available.
2. Add durable transcription/render task queue and bounded scheduling.
3. Continue segmented transcription, animated captions, feature registry, desktop and official providers.

No actual rights grants, downloads or publishing.
