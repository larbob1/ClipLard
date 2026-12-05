# ClipLard

Local-first automated video discovery, AI clipping, editing and authorized social publishing for Linux and Windows. No OpusClip or mandatory paid AI services.

**Status: v0.1.0 development foundation.** The current CLI registers local video candidates and stores their metadata in SQLite. It does not yet transcribe, render, download or publish videos.

## Try the foundation

Requires Python 3.12 or newer. From the repository root:

```sh
python -m cliplard --help
python -m cliplard status
python -m cliplard discover /path/to/your/videos
python -m unittest discover -s tests -v
```

Use `--data-dir PATH` before a subcommand to select an isolated data directory. Discovery records paths and file metadata only; it does not infer rights or upload files. Every candidate starts unverified. No external services, model downloads or account credentials are required.

See [ROADMAP.md](ROADMAP.md), [AGENTS.md](AGENTS.md) and [SECURITY.md](SECURITY.md). Only use permitted media acquisition and documented reuse rights. Live publishing requires explicit account authorization and is disabled by default.

A source license has not been selected yet; public repository visibility alone does not grant an open-source license.

## Resource preferences

Use `python -m cliplard settings-show` to inspect preferences and `python -m cliplard settings-set gpu_busy_percent 55` to change a value. These are stored locally and validated. They do not enforce resource limits yet. Existing databases upgrade transactionally; unsupported newer schemas are refused. Back up existing app data before development upgrades.

## Backup and recovery

Create a consistent snapshot of the current database with `python -m cliplard backup /path/to/new-backup.sqlite3`. The destination must not already exist. Restore only a trusted ClipLard backup using `python -m cliplard restore /path/to/backup.sqlite3 /path/to/new-data-directory`. The restore directory must not exist; the original database is untouched. Inspect the restored data using `python -m cliplard --data-dir /path/to/new-data-directory status`. Keep backups private: they include source paths and settings, not video files or credentials. Review reuse permissions again before any future processing or publishing. Current-schema backups only; automatic scheduled backups, in-place recovery and older-schema restore are not yet supported. An interrupted operation may leave a partial destination; do not use it as a backup.

## Campaign preferences

Create a paused manual campaign with `python -m cliplard campaign-create "Podcast clips" --topic "Interviews"`. List campaign IDs with `python -m cliplard campaign-list`. Use `campaign-update ID --daily-post-limit 3 --discovery-interval-minutes 30`, `campaign-duplicate ID "Copy"`, `campaign-pause ID` or `campaign-resume ID` to manage stored preferences. Changing automation mode pauses the campaign; duplicated campaigns always start manual and paused. No campaign command starts a worker, connects an account or publishes. These preferences are not yet enforced by a scheduler. Schema v3 adds campaigns; existing v2 databases migrate when opened. Backup restoration still requires the current schema; retain older backups and use the matching earlier application to inspect them.

## Local campaign discovery

Schema v4 adds campaign-specific local folders, filename include/exclude keywords, discovery history and candidate associations. Add a source with `source-add CAMPAIGN_ID /path/to/videos --include interview --exclude draft` (repeat keyword flags as needed). Sources start disabled. Use `source-list CAMPAIGN_ID`, `source-enable SOURCE_ID`, `source-disable SOURCE_ID` and `source-history SOURCE_ID`. Resume a campaign explicitly before a scan. `source-scan SOURCE_ID` runs one local scan; `discovery-due` lists eligible automatic sources, and `discovery-tick` performs one explicit scheduling pass. Only enabled sources in resumed semi-automatic or autonomous campaigns are scheduled. No background daemon, creator metadata, network providers or downloads yet. Filters are case-insensitive filename substrings, not AI analysis. Scans register candidates only, not reuse permission. Large scans hold a SQLite writer lock; future workers will use bounded batches. New schemas require matching-version backups.

## Durable local discovery jobs

Schema v5 adds a persistent local discovery queue. Use `python -m cliplard jobs-enqueue-due`, `jobs-list`, `jobs-work-once`, `jobs-recover` and `jobs-cancel JOB_ID`. Each command is explicit; no daemon runs automatically. Jobs use priorities, a single active job per source, bounded attempts, delayed retry and expiring lease tokens. A worker commits its claim before executing a scan. Only enabled sources in resumed non-manual campaigns can be claimed. Cancellation applies to queued work, not active workers or future scheduling. Direct campaign scans refuse sources with queued or running jobs. Queued workers walk folders outside write transactions and commit batches of up to 64 matches by default, checking campaign policy and renewing leases at checkpoints. A failed or interrupted scan may leave already committed unverified candidates; retries rescan and deduplicate. A single blocked filesystem operation may still outlast the lease. Direct scans still hold a writer lock; use the queue for larger folders. The queue is only for local metadata scans; no external posting retries are implemented.

## Dashboard and external metadata foundation

The status command now emits contract v2 with aggregate queued, running, completed, failed and cancelled discovery job counts. These are persisted states (a running lease may have expired). The desktop source requires contract v2; rebuild/reinstall the corresponding backend and frontend together. Clip and publication counts remain unavailable. Metadata-only provider fixtures support case-insensitive title/description filters, provider-scoped creator IDs, duration bounds and bounded deduplication. External network access, provider-specific API adapters, persistent external metadata and rights approval remain unimplemented.

## Offline provider metadata

Schema v6 stores external metadata separately from local source files, with provider-scoped deduplication and campaign associations. Python interfaces in `metadata_parsers.py` parse supplied UTF-8 YouTube videos.list JSON or video RSS XML documents (2 MiB / 1,000 item bounds). RSS excludes audio-only items, rejects DTD/entity declarations and does not persist enclosure URLs. `external_store.py` imports filtered metadata for an explicitly resumed campaign. These are backend interfaces only; no live fetching, CLI importer, automatic scheduling, media download, or rights approval. YouTube format reference: https://developers.google.com/youtube/data/reference/rest/v3/videos . RSS reference: https://podcasters.apple.com/support/823-podcast-requirements . Review API data retention requirements before enabling live integrations.

### Offline import commands and local eligibility

Use `python -m cliplard metadata-import CAMPAIGN_ID youtube /path/to/metadata.json` or `metadata-import CAMPAIGN_ID rss /path/to/feed.xml --feed-id STABLE_ID` with an explicitly resumed campaign. Optional repeatable `--include` / `--exclude` keywords and duration bounds are supported. `metadata-list CAMPAIGN_ID` lists stored candidates. `metadata-retention-preview --before UNIX_TIMESTAMP` counts stale records without deleting them. Import only metadata you are permitted to retain. No live API credentials or downloads are used.

Schema v7 adds campaign-scoped local processing permission records with documented human assertions, file SHA-256, expiration and revocation. The backend API in `eligibility.py` is not exposed as an approval CLI or UI yet; no worker consumes it. It does not certify copyright ownership or authorize publication. Legacy dashboard rights labels are not this eligibility decision. Future processing must recheck permissions and consume the same verified bytes. External metadata remains unverified. Actual retention deletion, provider refresh compliance and external permission workflows remain outstanding.

### Reviewed local permissions and verified inputs

For media you have independently confirmed you may process, use `permission-record CAMPAIGN_ID CANONICAL_PATH --evidence "non-secret permission reference" --confirm-reviewed` (optional `--expires-at UNIX_TIMESTAMP`). Use `permission-check CAMPAIGN_ID CANONICAL_PATH` and `permission-revoke CAMPAIGN_ID CANONICAL_PATH`. A recorded assertion does not establish copyright ownership or authorize posting. Use the canonical registered path for checking and revocation, even if the file is missing. These commands do not process media. The earlier statement that no approval CLI exists is superseded by these commands.

The Python `verified_input` context manager requires a resumed campaign and a current permission record, copies into a private temporary directory, checks the copied digest and rechecks permission before yielding. Default input copy limit is 2 GiB. Cleanup occurs on context exit, but abrupt termination may leave temporary files. This is not isolation from other processes running as the same OS user. Workers must recheck permission before committing output. No decoder, transcription engine or publication interface uses the snapshot yet.

### Local media tools

`media-inspect CAMPAIGN_ID CANONICAL_PATH --ffprobe /absolute/path/to/ffprobe` inspects eligible media from a verified temporary snapshot. It reports duration, dimensions, average frame rate and audio presence. Only explicitly configured trusted executables and known local containers are supported; network input protocols are disabled. This is not a decoder security sandbox. The internal `extract_audio` context manager creates a temporary 16 kHz mono PCM WAV from at most the first 600 seconds; callers must supply a verified snapshot, and this is not yet wired into a full transcription worker. Subprocess deadlines and output length checks are present; output is captured in memory before checking length. Use patched, trusted FFmpeg builds. No binaries or models are installed by ClipLard.

### Local transcription foundation

Schema v8 adds transcript storage tied to campaign, source fingerprint, provider/model provenance and extracted audio coverage. `transcription.py` defines validated millisecond segment and optional word timestamps and a synthetic fixture provider. `transcript_pipeline.py` connects verified media snapshots to temporary PCM extraction and an injected trusted local provider, rechecking permission before storage. Fixture transcripts are explicitly marked simulated; they are not real speech recognition. Only the extracted prefix (up to 600 seconds) is represented; no full-video coverage is implied. No Faster-Whisper adapter, model installation, CLI inference command, cache reuse, or automatic transcription worker yet. Transcript text is private local data included in database backups. The final permission recheck hashes the original under a writer lock; optimization and derived-data retention/revocation controls remain future work.

### Optional local Faster-Whisper adapter

The optional adapter now accepts an explicitly installed trusted Faster-Whisper package and local CTranslate2 model directory. Required nonempty assets: model.bin, config.json, tokenizer.json and preprocessor_config.json. It passes local_files_only=True, with no model identifier download fallback. Use a network-isolated environment for definitive offline validation; this is not an OS network sandbox. The command `transcribe-local CAMPAIGN_ID CANONICAL_PATH --ffmpeg ABSOLUTE_EXECUTABLE --model-dir ABSOLUTE_DIRECTORY --model-label LABEL` uses CPU/int8 by default; CUDA requires explicit `--device cuda --compute-type float16` or int8_float16. GPU runtime compatibility is not yet verified. Optional language code and CPU thread count are configurable. The command records a transcript of at most the first 600 seconds of audio, not necessarily the full video. Strict timestamp validation rejects malformed or overlapping model output rather than inventing timings. No package installation or model download is performed by the app. See upstream https://github.com/SYSTRAN/faster-whisper/blob/master/README.md and transcribe.py for local model requirements. The model label is user-provided provenance, not a cryptographically verified model revision. Model execution, resource monitoring, inference timeout/cancellation, full-video segmentation and retrieval remain outstanding.

### Highlight preview

`highlights-preview CAMPAIGN_ID TRANSCRIPT_ID` ranks whole-segment, nonoverlapping windows from a currently eligible local transcript. Use optional `--min-ms`, `--max-ms`, `--target-ms`, repeatable `--keyword`, and `--limit`. Defaults: 15–60 seconds, target 30 seconds, up to five suggestions. Ranking uses speech coverage, target length, keyword matches and ending punctuation. It is deterministic heuristic scoring, not semantic AI or a validated viral-performance predictor. Simulated transcripts are rejected, and a permission renewed after transcript creation requires fresh transcription. Suggestions cover only the stored audio prefix, not the entire source. No clips are rendered, candidates persisted, or posts published. Raw transcript text is not emitted by the preview command. Future rendering must independently recheck eligibility and verify source bytes.

### Persistent clip candidates

Schema v9 stores ranked candidates tied to a transcript ID, canonical transcript digest, original source digest and scoring method/settings. Run `candidates-generate CAMPAIGN_ID TRANSCRIPT_ID` with the same optional ranking parameters as highlights-preview. `candidates-list CAMPAIGN_ID` lists historical review states, not current permission decisions. `candidates-approve CAMPAIGN_ID CANDIDATE_ID --confirm-reviewed` explicitly approves a candidate for future local rendering; `candidates-reject CAMPAIGN_ID CANDIDATE_ID` rejects it, including after an earlier approval. Exact duplicates within a transcript/method retain their original score, settings and review state. Different transcripts can still generate duplicate or overlapping content. No auto-approval, rendering or publishing. The approved-candidate retrieval API rechecks current eligibility and provenance but is only a point-in-time gate. Renderer must use a verified snapshot and revalidate before committing output. Database writer locks are held during final permission hashing; optimizing those checks remains open.

### First local clip renderer

`clip-render CAMPAIGN_ID CANDIDATE_ID ABSOLUTE_OUTPUT.mp4 --ffmpeg ABSOLUTE_EXECUTABLE --ffprobe ABSOLUTE_EXECUTABLE` renders an explicitly reviewed, currently eligible candidate from a verified temporary source snapshot. Initial CPU H.264/AAC MP4 profile uses libx264, yuv420p, CRF 23, 128 kbps AAC, and even dimensions bounded to 1920 pixels per side. It retains coded aspect ratio with square-pixel output; display-aspect correction, vertical layout, captions, GPU encoding and advanced QC remain future work. Requires an audio stream. Start and duration are passed in milliseconds converted to seconds; output duration tolerance is 250 ms, not a frame-accuracy guarantee. A 256 MiB output limit, subprocess timeouts, codec checks and full selected-stream decode check are included. Staging uses a private directory on the destination filesystem, followed by an exclusive hard link; filesystems lacking hard links fail closed. Existing files are never overwritten. Final eligibility is rechecked before export. Exported clips are user-managed, not yet persisted in the database; a later revocation cannot retract an exported file. No publishing authorization or upload. Native FFmpeg test runs only if installed, and assumes the required encoders are available; no installation occurs.

### Local clip library and export journal

Schema v10 records rendered clip IDs, local output paths, source/transcript fingerprints, review timestamp, render profile, output SHA-256, size and media dimensions/duration. The journal is committed in prepared state before linking the validated output, then marked exported after the exclusive link succeeds. Known pre-link failures and destination collisions are marked failed. Interrupted or ambiguous exports remain prepared, even if a file matches the recorded digest; they are not automatically adopted, overwritten, retried or deleted. Prepared and exported paths remain reserved until a future explicit reconciliation workflow. Run `clips-list CAMPAIGN_ID` and `clips-verify CAMPAIGN_ID CLIP_ID` for local history and a separate file integrity/current permission check. An exported clip is not a publishing grant. Later revocation blocks current eligibility but does not remove user-managed exports. Existing exports created before schema v10 are not retroactively imported. Backups include library metadata, not video files. Native decoder CI skipped due to unavailable executables; no download or installation was attempted.

### Vertical render profiles

The existing clip-render command accepts optional `--profile`: `source-h264-aac-v1` (unchanged default), `vertical-crop-h264-aac-v1` (centered 9:16 crop), or `vertical-pad-h264-aac-v1` (fit entire frame on a black 9:16 canvas). Both vertical profiles produce 1080x1920, square-pixel H.264/AAC MP4 and use existing duration, size, codec and decode checks plus exact dimensions and sample-aspect-ratio checks. Profiles are fixed/versioned and persisted in the export journal. Inputs are treated as square coded pixels for these layouts; anamorphic display-aspect correction, very small source handling, subject tracking, captions, blur backgrounds and GPU encoding remain unfinished. Center crop may remove important subjects. Native test requires installed compatible FFmpeg/FFprobe. No publishing enabled.

### Clip-relative subtitle export

Run `captions-export CAMPAIGN_ID CLIP_ID ABSOLUTE_OUTPUT.srt` for an intact, eligible rendered clip. Default segment mode preserves complete segment text; optional `--mode words` groups actual word timestamps, falling back to complete segments when word timing is unavailable. Partial segments contribute only complete in-range words. Timestamps are relative to the reviewed clip start, limited by actual recorded clip duration, and validated for ordering and overlap. SRT is UTF-8, plain text with common markup delimiters neutralized; empty outputs are rejected. Permission, candidate provenance and output integrity are checked again before exclusive no-overwrite export. Returned JSON includes caption digest, clip and transcript digests, method and mode; subtitle sidecar provenance is not yet persisted in a database journal. Existing files are never overwritten. No burned-in or animated subtitles, styling, translation or automatic publishing. Word grouping is not linguistic resegmentation and may insert spaces inappropriate for some languages. Very long segment cues are not line-wrapped yet.

### Styled burned-in vertical captions

Two new fixed clip-render profiles: `vertical-crop-outline-h264-aac-v1` and `vertical-pad-box-h264-aac-v1`. These render an uncaptioned vertical intermediate and then burn clip-relative ASS captions with FFmpeg/libass. Styles use DejaVu Sans (font availability and fallback vary), white text with outline or box, fixed lower safe-margin placement, and at most three wrapped lines. Word groups use actual transcript timing; centisecond rounding stays within cue bounds. Overlong or empty cues can reject the render rather than silently truncate text. Transcript markup is neutralized, and a fixed relative subtitle filename is used in a private staging directory. Existing QC and permission gates apply; the versioned profile and source/transcript digests are recorded in the render journal, and the ASS digest is returned (not persisted separately). Requires a trusted FFmpeg build with libass. Two-pass encoding costs extra CPU time and can reduce quality. No animated highlighting, arbitrary font/style inputs, guaranteed glyph coverage, or publishing. Interrupted-export reconciliation remains open.
