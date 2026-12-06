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
