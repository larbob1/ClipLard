"""Durable execution observation schema installed by migration 45.

Structural constraints and inventory are not runtime attestation. Only the
configured worker's successful completion writes observations; no backfill.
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


def validate_structure(conn):
    """Check exact column layout, primary key and unique/FK relationships.

    Does not validate canonical row hashes or current media eligibility.
    Read-only; works on backup snapshots and query-only health connections.
    """
    columns=conn.execute(f"PRAGMA table_info({TABLE})").fetchall()
    if ([row[1] for row in columns]!=["observation_sha256",*FIELDS]
            or any(row[3]!=1 for row in columns)
            or [row[1] for row in columns if row[5]]!=["observation_sha256"]):
        raise ValueError("Execution observation schema columns differ")
    indexes=conn.execute(f"PRAGMA index_list({TABLE})").fetchall()
    # PRAGMA table-valued functions parameterize SQLite-generated index names.
    unique_keys=set()
    for row in indexes:
        if row[2] and not row[4]:
            unique_keys.add(tuple(v[0] for v in conn.execute(
                "SELECT name FROM pragma_index_info(?) ORDER BY seqno",(row[1],))))
    if unique_keys!={("observation_sha256",),("run_id","window_index")}:
        raise ValueError("Execution observation unique keys differ")
    groups={}
    for row in conn.execute(f"PRAGMA foreign_key_list({TABLE})"):
        groups.setdefault(row[0],[]).append((row[1],row[2],row[3],row[4],row[5],row[6]))
    foreign={tuple((v[1],v[2],v[3],v[4],v[5]) for v in sorted(group)) for group in groups.values()}
    expected={
        (("long_transcription_runs","campaign_id","campaign_id","NO ACTION","NO ACTION"),
         ("long_transcription_runs","run_id","id","NO ACTION","NO ACTION")),
        (("long_window_attempt_evidence","run_id","run_id","NO ACTION","NO ACTION"),
         ("long_window_attempt_evidence","window_index","window_index","NO ACTION","NO ACTION"),
         ("long_window_attempt_evidence","attempt","attempt","NO ACTION","NO ACTION"))}
    if foreign!=expected:
        raise ValueError("Execution observation foreign keys differ")
