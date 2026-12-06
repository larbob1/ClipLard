"""Proposed durable execution observation schema; NOT installed by migration 44.

Structural constraints are not attestation. Install only in disposable fixtures
until snapshot, migration and health inventories have been updated.
"""

TABLE="long_window_execution_observations"
FIELDS=("schema_version","kind","campaign_id","run_id","window_index","attempt",
        "source_audio_ms","start_ms","end_ms","core_start_ms","core_end_ms",
        "source_sha256","source_size_bytes","permission_sha256","config_sha256",
        "runtime_review_sha256","device","pcm_sha256","pcm_size_bytes","payload_sha256")
DIGEST_FIELDS=("source_sha256","permission_sha256","config_sha256",
               "runtime_review_sha256","pcm_sha256","payload_sha256")


def _hex_column(name,length):
    return (f"{name} TEXT NOT NULL CHECK(typeof({name})='text' AND "
            f"length(CAST({name} AS BLOB))={length} AND length({name})={length} "
            f"AND {name} NOT GLOB '*[^0-9a-f]*')")


def _int_column(name,low,high):
    return f"{name} INTEGER NOT NULL CHECK(typeof({name})='integer' AND {name} BETWEEN {low} AND {high})"


DDL=(f"""CREATE TABLE {TABLE} (
    {_hex_column("observation_sha256",64)} PRIMARY KEY,
    schema_version INTEGER NOT NULL CHECK(typeof(schema_version)='integer' AND schema_version=1),
    kind TEXT NOT NULL CHECK(kind='long-window-observation-v1'),
    {_hex_column("campaign_id",32)},
    {_hex_column("run_id",32)},
    {_int_column("window_index",0,255)},
    {_int_column("attempt",1,3)},
    {_int_column("source_audio_ms",1,7200000)},
    {_int_column("start_ms",0,7200000)},
    {_int_column("end_ms",0,7200000)},
    {_int_column("core_start_ms",0,7200000)},
    {_int_column("core_end_ms",0,7200000)},
    {_hex_column("source_sha256",64)},
    {_int_column("source_size_bytes",1,2147483648)},
    {_hex_column("permission_sha256",64)},
    {_hex_column("config_sha256",64)},
    {_hex_column("runtime_review_sha256",64)},
    device TEXT NOT NULL CHECK(device IN ('cpu','cuda')),
    {_hex_column("pcm_sha256",64)},
    {_int_column("pcm_size_bytes",32,19200000)},
    {_hex_column("payload_sha256",64)},
    CHECK(start_ms<=core_start_ms AND core_start_ms<core_end_ms
          AND core_end_ms<=end_ms AND end_ms<=source_audio_ms),
    CHECK(end_ms-start_ms BETWEEN 1 AND 600000),
    CHECK(pcm_size_bytes=(end_ms-start_ms)*32),
    UNIQUE(run_id,window_index),
    FOREIGN KEY(campaign_id,run_id) REFERENCES long_transcription_runs(campaign_id,id),
    FOREIGN KEY(run_id,window_index,attempt)
        REFERENCES long_window_attempt_evidence(run_id,window_index,attempt)
)""",)
