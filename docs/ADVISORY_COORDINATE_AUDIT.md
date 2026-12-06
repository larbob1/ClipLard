# Advisory downstream coordinate audit

## Coordinate domains

- Recorded source coverage: original recording time in integer milliseconds, at most 7,200,000. This is not probed media duration.
- Advisory proposal: source-relative start/end, duration 1,000–120,000 ms.
- Projected transcript: clip-local zero-based timestamps. Its digest remains the canonical legacy-shaped payload digest, but the payload must never be inserted as a source-prefix production transcript.
- Trimmed edit: a nested source interval whose zero-based clock starts at its own source origin.

`ClipTimeMap` provides strict conversions and nested trim bounds. No clamping, interpolation, rounding, or timestamp fabrication. The existing lineage projection now uses it without changing the manifest format or valid payload bytes.

## Existing consumers reviewed

| Consumer | Existing assumption | Advisory integration requirement |
| --- | --- | --- |
| captions.py | build_cues/build_emphasis_cues subtract the requested start from a source-prefix transcript | Pass the projected transcript and local bounds only. Partial segments use complete recorded words or are omitted. |
| caption_editor.py | Production candidate and verified transcript, stored cues are clip-relative | Separate advisory draft contract and explicit origin. Do not reuse production revision IDs. |
| timeline_editor.py | Approved candidate, absolute source trim, trim-relative keyframes | Map local edit bounds to source once; retain original lineage and separate trim origin. |
| timeline_preflight.py | Exact saved production revision, approval and permission | Separate advisory review, not a launch token. |
| renderer.py | Approved candidate, verified source snapshot, probed duration and original source seek | Future adapter must seek absolute source bounds, then use local cues/keyframes. Do not pass local zero as source seek. |
| transcript_reader.py | Production payload covers source prefix, maximum 600,000 ms | No promotion of a clipped transcript under existing prefix semantics. |

## Verification boundary

The mapping is pure and does not read media, authorize production or run FFmpeg. Synthetic tests exercise source timestamps beyond ten minutes, nested trims, caption generation, SRT timing and unchanged projection digest. Real-media seek and duration behavior still require native evidence. No rendering, editing writes, or caption export are introduced by this change.

Next: an exact advisory-only caption/trim compatibility report with counts and fingerprints, no text or media export, followed by separately reviewed draft and render integration.

## Advisory caption compatibility preview

`long_caption_compatibility.preview` reuses a single reconstructed projection and requires exact review, proposal and lineage fingerprints. It accepts integer clip-local trim bounds and segment, word-group or emphasis mode. Complete cues are mapped to source coordinates; only counts, coverage and canonical interval/SRT fingerprints are returned. Empty cue sets are represented explicitly. Oversized or invalid caption output is rejected. SRT bytes are validated in memory, not exported. The report digest binds the trim, mode and selected lineage; it is not a render token.

The `long-transcription-caption-compatibility` CLI accepts campaign/run IDs, exact review/proposal/lineage fingerprints, required local trim bounds, caption mode, review settings and an optional exact compatibility fingerprint. It opens the existing database read-only without migration or activity persistence. The desktop contract checks the selected projection, exact trim arithmetic, mode, cue/byte bounds and authorization flags; it does not independently recompute subtitle or interval hashes.

## Persistent advisory edit recipes

See [the advisory edit draft design](ADVISORY_EDIT_DRAFTS.md) for the canonical keyword-free recipe contract, exact replay and proposed retention boundaries. Storage is not enabled yet.

## Exact advisory conversion review — cycle 265

Internal metadata-only review now reconstructs a saved draft with an explicitly selected original caption base or exact saved correction record in one read snapshot. Both base and revision fingerprints are mandatory; a missing record or changed fingerprint fails without fallback. The review binds the database generation, parent/draft/record timestamps, journal and attempt evidence, original source coordinates and caption output metadata. A prior review digest may be supplied for exact comparison. Global generation rotation intentionally invalidates earlier reviews. The source eligibility check is repeated before and after releasing the snapshot. No text, SRT bytes or media path is returned.

The report always identifies outstanding native runtime, duration/seek, production coordinate adapter and production authorization prerequisites. Simulation, incomplete recorded attempt evidence and empty cues are additional blockers where applicable. Recorded evidence does not attest inference. No production conversion, candidate, transcript insertion, file export, render or publishing path is enabled. The generation-bound report is not a production authorization token. No CLI or native route yet. Disposable integration assertions cover original versus corrected selection, fingerprints, coordinate origin, no writes, generation drift, scope, missing records and revocation; CI pending.

## Read-only conversion review CLI — cycle 266

The fixed `long-transcription-conversion-review` command takes the campaign, lineage and draft identities, exactly one of `--original-captions` or `--record-sha256`, mandatory `--expected-base-sha256` and `--expected-revision-sha256`, and optional `--expected-review-sha256`. No implicit caption selection, fallback, write confirmation, arbitrary file path or production operation is provided. It opens only the existing current-schema database through the read-only report and suppresses persisted diagnostic activity. The bounded result contains metadata, exact source coordinates, fingerprints and blockers, never caption text or SRT bytes. Fresh eligibility and generation checks remain in the internal review.

Extended the disposable integration fixture to cover original and saved correction CLI results, exact review matching, changed and missing identities, mutually exclusive selection, missing arguments, unknown conversion confirmation and byte-for-byte database preservation. New CLI assertions await CI. Actual production conversion and desktop transport remain unimplemented.

## Desktop conversion review contract — cycle 267

The TypeScript verifier binds the metadata-only conversion report to an exact saved draft replay and explicit original caption page or saved revision metadata. The original page is verified using the unmodified caption-page contract; a corrected selection is matched to the stored revision metadata rather than an unpersisted edit. Both inputs and the response are snapshotted before asynchronous verification. The verifier independently computes the canonical review SHA-256, checks source coordinates, counts, caption fingerprints, journal and attempt evidence, timestamps, generation, explicit blockers and all disabled production flags. A new generation is valid on a fresh review but cannot satisfy a prior digest. The verifier cannot attest native inference, prove full cue content from one page, or establish current eligibility independently of the backend. Runtime assertions cover both selections, rehashed metadata substitutions, stale review, generation drift, false readiness, omitted blockers and private text fields. No desktop invoke or production conversion is enabled. New runtime assertions await CI.

## Fixed conversion review transport — cycle 268

The fixed native route accepts exact campaign, lineage and draft identities, an explicit original/saved-revision discriminator with matching optional record digest, mandatory base and revision fingerprints, and an optional prior review digest. It sends only fixed flags to the read-only conversion review CLI. No arbitrary paths, text payloads, write confirmation or conversion operation. The frontend snapshots the replay and caption selection and validates it before invocation using the same extracted selection metadata helper as the response verifier. The returned metadata and canonical fingerprint are checked against that same snapshot. Static inventory inspection matched all 63 registered handlers, frontend invocations, fixed CLI routes and input limits. New runtime and Python CI pending. No visible conversion review controls, native execution or production operation.

## Explicit desktop conversion prerequisite review — cycle 269

The saved caption revision history now offers explicit original-caption and exact saved-revision review actions. Opening either clears recovered text, cancels the active recovery view and excludes removal and other history actions until the review is closed. The selected scope is bound to the current historical outcome. The review starts only after a distinct button action, reconstructs the selected draft afresh, and verifies the original caption page in memory when needed. No caption page or private text is retained in panel state or displayed. Saved corrections are selected by exact historical metadata, never by unsaved edits or silent fallback.

The result displays absolute source coordinates, clip-local duration, recorded coverage (not verified media duration), cue counts, in-memory subtitle size, recorded evidence and explicit blockers. Exact recheck uses the prior digest with fresh reconstruction; a failed or pending recheck hides the old result, preserving only its fingerprint for explicit retry. A new review discards that checkpoint and does not silently update a failed comparison. Request/scope identity and cancellation fence delayed responses. No production approval, candidate creation, export, render, publishing or media playback control is present. Static regression guard and native checklist updated. React interaction and actual IPC remain unverified.

## Pure coordinate preparation — cycle 270

A new internal `advisory_coordinate_adapter.prepare` function constructs an immutable coordinate projection from the exact saved draft recipe, reconstructed compatibility and original cues, with explicit original-caption or canonical saved-record selection. It requires both expected base and revision fingerprints, rejects missing or mismatched saved record bytes, and performs no fallback. The absolute source seek/end are derived from the proposal and its explicit nested trim; the subtitle clock starts at zero relative to that trim, not the proposal or source origin. Complete cues are checked for exact source/local round trips, order and bounds. The source interval digest and re-encoded SRT fingerprint and length must match the reconstructed evidence. Empty cues and exact boundary cues are supported without shortening the selected source interval.

The immutable result retains private cue objects in memory (excluded from repr), a text-free canonical manifest and digest. The manifest identifies recorded source coverage, not measured media duration. It does not attest eligibility, persistence, runtime, production lineage or authorization. No database, media access, encoder, legacy transcript insertion, file output or native/CLI route. This is a pure preparation layer, not an integrated production adapter. Tests cover source seek beyond 600 seconds, saved correction selection, unchanged timing, malformed selection, empty and boundary cues, stale trim, deterministic identity and disabled production flags. New CI pending.

## Coordinate-bound conversion review — cycle 271

The exact conversion review now invokes pure coordinate preparation inside its existing read-only generation and eligibility snapshot. Original and saved caption selections are reconstructed by the shared adapter; the selected absolute source seek and trim-relative caption interval evidence are rechecked and bound to the canonical coordinate manifest. The public metadata-only review is now schema version 2, kind advisory-conversion-review-v2, with coordinate_manifest_sha256, caption_time_basis and coordinate_arithmetic_checked in its fingerprint. Old version 1 review digests require an explicit fresh review; there is no silent compatibility fallback. The coordinate manifest itself remains version 1 and independent of database generation; the enclosing review binds generation and exact historical identities.

The desktop independently reconstructs the coordinate manifest from verified replay and selection metadata, computes its SHA-256, and checks the enclosing review digest and all disabled production flags. It displays arithmetic verification and manifest identity without claiming actual native media seek or duration. No private cue objects or SRT bytes are returned. Production coordinate integration and authorization are still explicit blockers: the pure adapter is not a production worker or render authorization. Python integration assertions cover both selections, independent manifest reconstruction, old review rejection and generation drift; runtime assertions cover rehashed malformed manifests, false timing basis and old format. New CI pending.

## Proposed production admission intent — cycle 272

The pure internal production_admission.prepare function validates the complete advisory conversion review v2 shape, canonical digest, source interval, selection, caption metadata and disabled flags. It creates a deterministic, text-free proposed local captioned render intent bound to the review, coordinate manifest, generation, source interval, selected caption identity and a fixed profile. The initial scope deliberately includes only the static CPU vertical crop-outline and pad-box captioned profiles, with no automatic fallback or arbitrary filter. This is not an authorization token, persisted request or worker entry point. Even a syntactically valid, rehashed non-simulated report is denied.

Future admission must obtain native inference provenance from trusted execution bound to exact run, configuration, input snapshot and journal (not caller-supplied simulated=false). The existing executable-byte review explicitly does not verify package code, loaded libraries or inference. Reconstruct and verify current permission and exact source bytes using a bounded verified_input snapshot; probe duration and seek on that same snapshot. Bind explicit human confirmation to one fresh intent, profile, generation, permission and runtime identity; use a separate transactional production admission record and recheck before publication of any local output. Reject stale or revoked evidence, never reuse advisory reports as grants, never insert a clipped transcript as a legacy source prefix. Native verification, worker integration and authorization are not implemented. Existing eligibility at review time does not establish freshness at admission. No publication permission follows from local render permission.

The integration fixture exercises both caption selections, deterministic profile-specific intent fingerprints, malformed reports, stale identities, disabled flags and fabricated but rehashed metadata that remains denied. New CI pending.

## Recorded native provenance inventory — cycle 273

The existing configured worker records a runtime byte-review digest and final transcript payload hash. Its guard checks registered model configuration, executable bytes, package metadata and container duration, while the PCM extractor checks sample count. These checks do not attest loaded package code, shared libraries, exact decoded audio identity or seek accuracy. Existing completed attempt rows can be synthetic; neither a non-simulated run flag nor complete recorded coverage grants production authority.

The new internal long_provenance_review.preview/report reconstructs the complete journal under a read-only snapshot and revalidates eligibility. Exact journal and attempt evidence fingerprints are mandatory; an optional inventory fingerprint fences rechecks. It hashes the ordered window plan, final payload identities, recorded runtime review identities and missing final attempts, and binds the summary to run, configuration and permission fingerprints. The response is bounded metadata only, excluding paths, transcripts and individual private payloads. It reports missing final attempts, unrecorded history and mixed recorded runtime reviews as distinct blockers; a uniform complete recorded history remains blocked. No new trusted execution receipts are created or inferred. This is not a worker, admission grant or native attestation. Tests use synthetic database rows for complete, mixed, incomplete, stale and revoked evidence.

A future trusted producer must record actual source snapshot and decoded PCM identities, bound observed runtime/model identity, and completion evidence in the same transaction as the accepted payload. Native seek accuracy and loaded runtime verification require separate acceptance. Do not backfill these claims into historical attempts.

## Combined exact conversion prerequisite snapshot — cycle 274

The internal advisory_conversion_prerequisites.preview/report accepts an explicit original or saved caption selection, exact base/revision and a mandatory prior conversion review v2 digest. It reconstructs the review and recorded provenance inventory in the same caller-owned read transaction, with exact journal and attempt evidence matching and final eligibility checks before and after releasing the snapshot. Shared internal helpers avoid a second merge and preserve both existing public review formats. The bounded metadata-only envelope has its own v1 identity binding campaign, lineage, draft, generation and both nested digests. An optional prior prerequisite digest fences exact comparisons. Fresh reconstruction does not silently refresh an outdated review.

Original and saved corrections share the same run inventory but distinct prerequisite fingerprints. Database generation rotation invalidates the combined review without changing recorded run provenance. Missing or changed evidence and revoked permission fail closed. No caption text, local media path, worker launch, trusted execution receipt or production authorization is returned. No CLI/IPC exposure yet. Integration tests exercise both selections, exact digest, stale review and envelope, generation drift, idle transaction ownership, no writes and revoked permission.

Trusted receipt design remains a separate next step; no historical row may be upgraded to native attestation merely because its recorded inventory is complete.
