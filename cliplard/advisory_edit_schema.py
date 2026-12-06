"""Advisory edit draft schema installed transactionally by migration 42.

Structural constraints only. Canonical recipe and parent manifest verification,
current eligibility, idempotency and per-lineage quota are application duties.
"""
DDL=(
    """CREATE UNIQUE INDEX advisory_lineage_campaign_identity
        ON advisory_clip_lineage(campaign_id,lineage_sha256)""",
    """CREATE TABLE advisory_edit_drafts (
        draft_sha256 TEXT PRIMARY KEY NOT NULL CHECK(typeof(draft_sha256)='text' AND length(CAST(draft_sha256 AS BLOB))=64 AND length(draft_sha256)=64 AND draft_sha256 NOT GLOB '*[^0-9a-f]*'),
        campaign_id TEXT NOT NULL CHECK(typeof(campaign_id)='text' AND length(CAST(campaign_id AS BLOB))=32 AND length(campaign_id)=32 AND campaign_id NOT GLOB '*[^0-9a-f]*'),
        lineage_sha256 TEXT NOT NULL CHECK(typeof(lineage_sha256)='text' AND length(CAST(lineage_sha256 AS BLOB))=64 AND length(lineage_sha256)=64 AND lineage_sha256 NOT GLOB '*[^0-9a-f]*'),
        recipe_json TEXT NOT NULL CHECK(typeof(recipe_json)='text' AND length(CAST(recipe_json AS BLOB)) BETWEEN 1 AND 4096 AND instr(recipe_json,char(0))=0),
        recorded_at INTEGER NOT NULL CHECK(typeof(recorded_at)='integer' AND recorded_at BETWEEN 0 AND 4102444800),
        FOREIGN KEY(campaign_id,lineage_sha256)
            REFERENCES advisory_clip_lineage(campaign_id,lineage_sha256)
            ON DELETE RESTRICT ON UPDATE RESTRICT
    )""",
    """CREATE INDEX advisory_edit_draft_history
        ON advisory_edit_drafts(campaign_id,lineage_sha256,recorded_at,draft_sha256)""",
)
