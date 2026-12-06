# Advisory caption text editing contract

The production caption editor is tied to approved candidates and its own revision and approval table. Do not reuse that table, its base identity or its approval function for long-transcription advisory drafts.

## Initial text correction

A saved draft binds the original review, clip projection, trim and caption compatibility. The pure text contract accepts only reconstructed original cues with matching draft and compatibility fingerprints, source intervals, SRT digest, byte count and coverage. The base fingerprint includes the original cue text and both local and source times. Corrections bind to an exact base and original cue fingerprint; ordered unique indices identify replacements. No-op patches, unknown fields, markup delimiters, control characters, ambiguous SRT arrows and noncanonical whitespace are rejected rather than silently rewritten. Unicode text is supported; directional control characters are excluded from replacements. No word timing or transcription evidence is created by manual edits. Text corrections preserve count, order and boundaries; manually changed text is explicitly marked. A revision fingerprint binds the patch list to the original base. The original saved recipe remains text-free.

Bounds: 2,000 cues, 500 characters per cue, 256 KiB canonical base/revision and revised-row payloads. Larger valid compatibility previews remain available as metadata but cannot use this initial editor. Empty caption collections are inspectable but have no replaceable cues. The internal pure helper is not an authorization check and does not return a production approval or write anything.

## Privacy and next stages

Before exposing text, reconstruct a saved draft and its original cues under one read transaction, recheck current local source eligibility before and after releasing it, and require an explicit editor-open action. Historical draft lists must stay text-free after revocation. Share the existing compatibility cue derivation to avoid duplicate timing logic. Use bounded per-page text responses below the existing native 64 KiB cap, or a separately reviewed transport; never place caption text in diagnostics, process arguments or logs. Use bounded stdin for future corrections, not arbitrary paths. No automatic export, network transfer or telemetry.

Start with transient text edits only. Persisting manual caption revisions needs a separate privacy/retention design, explicit local save, an isolated schema and fresh reconstruction, immutable parent and base binding, revision quota and stale-head protection. Backups will retain saved text if persistence is enabled; do not silently expose or delete it. Manual timing changes require a separate explicit coordinate contract, visible distinction from recorded evidence and independent validation. Native media playback, real duration validation, render approval and production conversion remain separate gates.

No new CLI, UI, schema migration, persistence or export is included in this cycle.

## Internal caption page reader

The metadata compatibility path and explicit caption reader now share one internal cue derivation. Saved draft replay and text reads share the exact saved parent, recipe and journal reconstruction. Text pages require current eligibility checks inside and after a read transaction; history and ordinary replay remain text-free. Eight cues per page, at most 250 pages, with an exact base fingerprint required beyond the first page. The default ASCII JSON wire representation including newline is checked against the 65,536-byte native output ceiling; non-BMP text expansion is covered by a synthetic fixture. The internal reader is not yet exposed via CLI/IPC/UI. No corrections are persisted or exported.

## CLI text access and transient corrections

`long-transcription-caption-page CAMPAIGN LINEAGE DRAFT` returns one explicit text page, optionally fenced by `--expected-base-sha256` (required beyond page zero). `long-transcription-caption-correction-preview CAMPAIGN LINEAGE DRAFT` accepts a single UTF-8 JSON request through stdin, limited to 16,384 bytes and the existing strict JSON depth/node/duplicate-field checks. Exact keys: `page`, `expected_base_sha256`, `replacements`. Every replacement supplies `index`, `expected_cue_sha256`, `text` in increasing index order. Each preview reconstructs the original saved draft, applies the entire bounded replacement list anew, rechecks source eligibility, and returns the requested page of the resulting revision. An empty list restores the original preview; no implicit merging or session persistence. Correction text is never a command-line argument. Diagnostic errors are generic and activity persistence is disabled for both routes. The response remains local stdout; callers must avoid capturing private text in logs. Desktop IPC and interactive editor are not yet connected.

## Desktop text contracts

The desktop validates page identity against an exact saved-draft replay, count, bounds, coordinates, coverage, correction markers, text lengths and disabled production flags. Corrections are serialized as exact UTF-8 JSON under the existing 16 KiB input limit. Asynchronous Web Crypto checks independently reconstruct revision SHA-256 and each visible unchanged cue hash; changed cues bind to the original hash in the requested patch. A page alone cannot attest the full original base, all source cue intervals or the SRT payload; the backend remains authoritative. IPC and visible editor integration remain pending. No persistence is introduced.
