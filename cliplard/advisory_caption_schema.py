"""Advisory caption revision DDL installed transactionally by migration 43.

The future writer must verify canonical records, exact parent replay, current
eligibility, timestamps, idempotency and bounded quotas under a writer lock.
SQL constraints alone do not establish any production authorization.
"""

MAX_REVISIONS_PER_DRAFT=25
MAX_REVISIONS_PER_LINEAGE=100

DDL=(
    """CREATE UNIQUE INDEX advisory_draft_campaign_identity
        ON advisory_edit_drafts(campaign_id,lineage_sha256,draft_sha256)""",
    """CREATE TABLE advisory_caption_revisions (
        record_sha256 TEXT PRIMARY KEY NOT NULL CHECK(typeof(record_sha256)='text' AND length(CAST(record_sha256 AS BLOB))=64 AND length(record_sha256)=64 AND record_sha256 NOT GLOB '*[^0-9a-f]*'),
        campaign_id TEXT NOT NULL CHECK(typeof(campaign_id)='text' AND length(CAST(campaign_id AS BLOB))=32 AND length(campaign_id)=32 AND campaign_id NOT GLOB '*[^0-9a-f]*'),
        lineage_sha256 TEXT NOT NULL CHECK(typeof(lineage_sha256)='text' AND length(CAST(lineage_sha256 AS BLOB))=64 AND length(lineage_sha256)=64 AND lineage_sha256 NOT GLOB '*[^0-9a-f]*'),
        draft_sha256 TEXT NOT NULL CHECK(typeof(draft_sha256)='text' AND length(CAST(draft_sha256 AS BLOB))=64 AND length(draft_sha256)=64 AND draft_sha256 NOT GLOB '*[^0-9a-f]*'),
        revision_sha256 TEXT NOT NULL CHECK(typeof(revision_sha256)='text' AND length(CAST(revision_sha256 AS BLOB))=64 AND length(revision_sha256)=64 AND revision_sha256 NOT GLOB '*[^0-9a-f]*'),
        record_json TEXT NOT NULL CHECK(typeof(record_json)='text' AND length(CAST(record_json AS BLOB)) BETWEEN 1 AND 18432 AND instr(record_json,char(0))=0),
        recorded_at INTEGER NOT NULL CHECK(typeof(recorded_at)='integer' AND recorded_at BETWEEN 0 AND 4102444800),
        UNIQUE(draft_sha256,revision_sha256),
        FOREIGN KEY(campaign_id,lineage_sha256,draft_sha256)
            REFERENCES advisory_edit_drafts(campaign_id,lineage_sha256,draft_sha256)
            ON DELETE RESTRICT ON UPDATE RESTRICT
    )""",
    """CREATE INDEX advisory_caption_revision_history
        ON advisory_caption_revisions(campaign_id,lineage_sha256,draft_sha256,recorded_at,record_sha256)""",
)
