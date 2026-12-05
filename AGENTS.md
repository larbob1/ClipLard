# Contributor instructions

Continue the existing repository and roadmap. Work in small reviewable changes; report actual test evidence and outstanding gaps. Do not claim a feature or release complete without verification.

- Local AI only by default; no OpusClip integration or mandatory cloud AI.
- Keep source discovery separate from media acquisition and rights eligibility.
- Never treat discoverability or a public URL as permission to reuse media.
- Use official APIs and supported publishing workflows. Respect age/account eligibility, quotas, consent and platform rules.
- Live posting defaults off. Mock integrations in automated tests; no real uploads, paid transactions, model downloads or account connections during tests.
- Never commit credentials, databases, media, caches or private account data. Redact sensitive values from logs.
- Preserve queues and reconcile remote results before retries to prevent duplicate posts.
- Document migrations and test Windows/Linux compatibility.
- Keep UI, orchestration, media processing and provider adapters separate.

## Independent development queue

Read `INDEPENDENT_BACKLOG.md` on continuation. Select the next dependency-ready item, correct regressions first, and move past approval/environment blockers while recording them in `DEFERRED.md`. The queue is planning scope, not expanded authorization. Record evidence for each completed item and avoid duplicating already implemented work.
