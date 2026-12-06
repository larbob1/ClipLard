"""Proposed isolated advisory lineage schema, not installed by migrate() yet.

Keep the source origin separate from the clip-local payload identity. No
production candidate, transcript, rendering or publishing relationship.
These statements are staged for migration review and disposable SQL tests.
"""

# Composite parent key prevents a run from being attributed to another campaign.
# This index must be installed before the table in a future schema migration.
DDL=(
    """CREATE UNIQUE INDEX long_run_campaign_identity
        ON long_transcription_runs(campaign_id,id)""",
    """CREATE TABLE advisory_clip_lineage (
        lineage_sha256 TEXT PRIMARY KEY NOT NULL CHECK(length(lineage_sha256)=64 AND lineage_sha256 NOT GLOB '*[^0-9a-f]*'),
        campaign_id TEXT NOT NULL CHECK(length(campaign_id)=32 AND campaign_id NOT GLOB '*[^0-9a-f]*'),
        run_id TEXT NOT NULL CHECK(length(run_id)=32 AND run_id NOT GLOB '*[^0-9a-f]*'),
        journal_sha256 TEXT NOT NULL CHECK(length(journal_sha256)=64 AND journal_sha256 NOT GLOB '*[^0-9a-f]*'),
        review_sha256 TEXT NOT NULL CHECK(length(review_sha256)=64 AND review_sha256 NOT GLOB '*[^0-9a-f]*'),
        proposal_sha256 TEXT NOT NULL CHECK(length(proposal_sha256)=64 AND proposal_sha256 NOT GLOB '*[^0-9a-f]*'),
        attempt_evidence_sha256 TEXT NOT NULL CHECK(length(attempt_evidence_sha256)=64 AND attempt_evidence_sha256 NOT GLOB '*[^0-9a-f]*'),
        config_sha256 TEXT NOT NULL CHECK(length(config_sha256)=64 AND config_sha256 NOT GLOB '*[^0-9a-f]*'),
        permission_sha256 TEXT NOT NULL CHECK(length(permission_sha256)=64 AND permission_sha256 NOT GLOB '*[^0-9a-f]*'),
        clip_transcript_sha256 TEXT NOT NULL CHECK(length(clip_transcript_sha256)=64 AND clip_transcript_sha256 NOT GLOB '*[^0-9a-f]*'),
        simulated INTEGER NOT NULL CHECK(simulated IN (0,1)),
        complete_evidence INTEGER NOT NULL CHECK(complete_evidence IN (0,1)),
        source_audio_ms INTEGER NOT NULL CHECK(typeof(source_audio_ms)='integer' AND source_audio_ms BETWEEN 1 AND 7200000),
        source_start_ms INTEGER NOT NULL CHECK(typeof(source_start_ms)='integer' AND source_start_ms>=0),
        source_end_ms INTEGER NOT NULL CHECK(typeof(source_end_ms)='integer' AND source_end_ms<=source_audio_ms),
        clip_audio_ms INTEGER NOT NULL CHECK(typeof(clip_audio_ms)='integer' AND clip_audio_ms BETWEEN 1000 AND 120000),
        segment_count INTEGER NOT NULL CHECK(typeof(segment_count)='integer' AND segment_count BETWEEN 1 AND 64),
        word_count INTEGER NOT NULL CHECK(typeof(word_count)='integer' AND word_count BETWEEN 0 AND segment_count*2000),
        recorded_at INTEGER NOT NULL CHECK(typeof(recorded_at)='integer' AND recorded_at BETWEEN 0 AND 4102444800),
        CHECK(source_end_ms-source_start_ms=clip_audio_ms),
        CHECK(simulated=0 OR complete_evidence=0),
        UNIQUE(campaign_id,run_id,proposal_sha256),
        FOREIGN KEY(campaign_id,run_id) REFERENCES long_transcription_runs(campaign_id,id)
    )""",
    """CREATE INDEX advisory_lineage_history
        ON advisory_clip_lineage(campaign_id,recorded_at,lineage_sha256)""",
)
