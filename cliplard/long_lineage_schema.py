"""Isolated advisory lineage schema installed by migration 41.

Keep the source origin separate from the clip-local payload identity. No
production candidate, transcript, rendering or publishing relationship.
The migration installs these statements transactionally.
"""

# Composite parent key prevents a run from being attributed to another campaign.
# This index must be installed before the table.
DDL=(
    """CREATE UNIQUE INDEX long_run_campaign_identity
        ON long_transcription_runs(campaign_id,id)""",
    """CREATE TABLE advisory_clip_lineage (
        lineage_sha256 TEXT PRIMARY KEY NOT NULL CHECK(typeof(lineage_sha256)='text' AND length(CAST(lineage_sha256 AS BLOB))=64 AND length(lineage_sha256)=64 AND lineage_sha256 NOT GLOB '*[^0-9a-f]*'),
        campaign_id TEXT NOT NULL CHECK(typeof(campaign_id)='text' AND length(CAST(campaign_id AS BLOB))=32 AND length(campaign_id)=32 AND campaign_id NOT GLOB '*[^0-9a-f]*'),
        run_id TEXT NOT NULL CHECK(typeof(run_id)='text' AND length(CAST(run_id AS BLOB))=32 AND length(run_id)=32 AND run_id NOT GLOB '*[^0-9a-f]*'),
        journal_sha256 TEXT NOT NULL CHECK(typeof(journal_sha256)='text' AND length(CAST(journal_sha256 AS BLOB))=64 AND length(journal_sha256)=64 AND journal_sha256 NOT GLOB '*[^0-9a-f]*'),
        review_sha256 TEXT NOT NULL CHECK(typeof(review_sha256)='text' AND length(CAST(review_sha256 AS BLOB))=64 AND length(review_sha256)=64 AND review_sha256 NOT GLOB '*[^0-9a-f]*'),
        proposal_sha256 TEXT NOT NULL CHECK(typeof(proposal_sha256)='text' AND length(CAST(proposal_sha256 AS BLOB))=64 AND length(proposal_sha256)=64 AND proposal_sha256 NOT GLOB '*[^0-9a-f]*'),
        attempt_evidence_sha256 TEXT NOT NULL CHECK(typeof(attempt_evidence_sha256)='text' AND length(CAST(attempt_evidence_sha256 AS BLOB))=64 AND length(attempt_evidence_sha256)=64 AND attempt_evidence_sha256 NOT GLOB '*[^0-9a-f]*'),
        config_sha256 TEXT NOT NULL CHECK(typeof(config_sha256)='text' AND length(CAST(config_sha256 AS BLOB))=64 AND length(config_sha256)=64 AND config_sha256 NOT GLOB '*[^0-9a-f]*'),
        permission_sha256 TEXT NOT NULL CHECK(typeof(permission_sha256)='text' AND length(CAST(permission_sha256 AS BLOB))=64 AND length(permission_sha256)=64 AND permission_sha256 NOT GLOB '*[^0-9a-f]*'),
        clip_transcript_sha256 TEXT NOT NULL CHECK(typeof(clip_transcript_sha256)='text' AND length(CAST(clip_transcript_sha256 AS BLOB))=64 AND length(clip_transcript_sha256)=64 AND clip_transcript_sha256 NOT GLOB '*[^0-9a-f]*'),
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
