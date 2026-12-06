"""Staged durable intent storage primitive for metadata and translation.

Installed by migrations 46–47; not invoked by any production mutation path.
No acknowledgement/clearing API until worker lifetime and evidence are fenced.
"""
from contextlib import contextmanager
import uuid

from . import desktop_metadata_recovery, desktop_translation_recovery
from . import publication_drafts as drafts
from .crop_plans import _hex
from .scheduler_config import _epoch

KINDS=("metadata","subtitle")
TABLE="local_write_recovery"
MAX_REFERENCE=1024
DDL_46="""CREATE TABLE local_write_recovery (
    kind TEXT PRIMARY KEY NOT NULL CHECK(kind IN ('metadata','subtitle')),
    generation TEXT NOT NULL CHECK(length(generation)=32),
    reference_json TEXT CHECK(reference_json IS NULL OR length(CAST(reference_json AS BLOB)) BETWEEN 1 AND 1024),
    reference_sha256 TEXT CHECK(reference_sha256 IS NULL OR length(reference_sha256)=64),
    admitted_at INTEGER CHECK(admitted_at IS NULL OR admitted_at BETWEEN 0 AND 4102444800),
    CHECK((reference_json IS NULL)=(reference_sha256 IS NULL)),
    CHECK((reference_json IS NULL)=(admitted_at IS NULL))
)"""
DDL=DDL_46.replace("    CHECK((reference_json IS NULL)=(reference_sha256 IS NULL)),",
    "    phase TEXT NOT NULL CHECK(phase IN (\'idle\',\'ready\',\'spent\')),\n"
    "    CHECK((phase=\'idle\')=(reference_json IS NULL)),\n"
    "    CHECK((reference_json IS NULL)=(reference_sha256 IS NULL)),")


def _generation(value):
    if not isinstance(value,str) or len(value)!=32 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Invalid local recovery generation")
    return value


def _reference(kind,raw):
    if kind=="metadata":
        value=desktop_metadata_recovery._request(raw)
    elif kind=="subtitle":
        value=desktop_translation_recovery._request(raw)
    else:
        raise ValueError("Unsupported local recovery kind")
    canonical=drafts._json(value)
    if canonical!=raw or len(canonical.encode("utf-8"))>MAX_REFERENCE:
        raise ValueError("Noncanonical local recovery reference")
    return value


def initialize_46_locked(conn):
    """Explicit migration helper only; never called during inspection/admission."""
    if not conn.in_transaction:
        raise ValueError("Journal initialization requires migration transaction")
    conn.execute(DDL_46)
    conn.executemany("INSERT INTO local_write_recovery VALUES (?,?,NULL,NULL,NULL)",
                     [(kind,uuid.uuid4().hex) for kind in KINDS])
    _read_state(conn,legacy=True)


def initialize_locked(conn):
    """Install current schema in isolated fixtures."""
    initialize_46_locked(conn)
    upgrade_47_locked(conn)


def upgrade_47_locked(conn):
    """Preserve older intents as spent: never infer an unused admission."""
    if not conn.in_transaction:
        raise ValueError("Journal upgrade requires migration transaction")
    old=_read_state(conn,legacy=True)
    conn.execute("DROP TABLE local_write_recovery")
    conn.execute(DDL)
    for kind,record in old.items():
        reference=record["reference"]
        conn.execute("INSERT INTO local_write_recovery VALUES (?,?,?,?,?,?)",
                     (kind,record["generation"],None if reference is None else drafts._json(reference),
                      record["reference_sha256"],record["admitted_at"],
                      "idle" if reference is None else "spent"))
    read_locked(conn)


def read_locked(conn):
    """Validate the complete staged two-kind inventory in one transaction."""
    if not conn.in_transaction:
        raise ValueError("Journal inventory requires active transaction")
    return read_state(conn)


def read_state(conn):
    """Validate exact schema and bounded inventory; no logical write."""
    return _read_state(conn,legacy=False)


def _read_state(conn,*,legacy):
    schema=conn.execute("SELECT type,sql FROM sqlite_schema WHERE name=?", (TABLE,)).fetchall()
    if schema!=[("table",DDL_46 if legacy else DDL)]:
        raise ValueError("Invalid local recovery table structure")
    rows=conn.execute("""SELECT kind,generation,
        CASE WHEN typeof(reference_json)='text' AND length(CAST(reference_json AS BLOB))<=1024
             THEN reference_json END,reference_sha256,admitted_at,reference_json IS NULL
        """+(",NULL" if legacy else ",phase")+" FROM local_write_recovery ORDER BY kind LIMIT 3").fetchall()
    if len(rows)!=len(KINDS) or {row[0] for row in rows}!=set(KINDS):
        raise ValueError("Incomplete local recovery inventory")
    records={}
    for kind,generation,raw,digest,admitted,empty,phase in rows:
        _generation(generation)
        if empty==1:
            if raw is not None or digest is not None or admitted is not None or (not legacy and phase!="idle"):
                raise ValueError("Invalid empty local recovery slot")
            records[kind]={"generation":generation,"reference":None,"reference_sha256":None,"admitted_at":None,"phase":"idle"}
        else:
            if empty!=0 or not isinstance(raw,str) or not _hex(digest) or drafts._digest(raw)!=digest or (not legacy and phase not in ("ready","spent")):
                raise ValueError("Invalid local recovery record")
            reference=_reference(kind,raw)
            _epoch(admitted)
            records[kind]={"generation":generation,"reference":reference,"reference_sha256":digest,"admitted_at":admitted,"phase":"spent" if legacy else phase}
    return records


def inspect(conn):
    """Read-only logical observation; does not initialize or grant authority."""
    if conn.in_transaction:
        raise ValueError("Journal inspection requires idle connection")
    with conn:
        conn.execute("BEGIN")
        return read_locked(conn)


def admit(conn,kind,reference,*,expected_generation,admitted_at):
    """Commit one unresolved intent. Never executes or authorizes a mutation."""
    if conn.in_transaction:
        raise ValueError("Journal admission requires idle connection")
    if kind not in KINDS or not isinstance(reference,dict):
        raise ValueError("Invalid local recovery admission")
    _generation(expected_generation)
    _epoch(admitted_at)
    raw=drafts._json(reference)
    _reference(kind,raw)
    digest=drafts._digest(raw)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        current=read_locked(conn)[kind]
        if current["generation"]!=expected_generation or current["reference"] is not None:
            raise ValueError("Local recovery slot unavailable")
        generation=uuid.uuid4().hex
        changed=conn.execute("""UPDATE local_write_recovery
            SET generation=?,reference_json=?,reference_sha256=?,admitted_at=?,phase='ready'
            WHERE kind=? AND generation=? AND phase='idle' AND reference_json IS NULL""",
            (generation,raw,digest,admitted_at,kind,expected_generation)).rowcount
        if changed!=1:
            raise ValueError("Local recovery admission changed")
        return read_locked(conn)[kind]


def rotate_restored_locked(conn):
    """Fence stale references in a new restored copy; preserve unresolved intent."""
    before=read_locked(conn)
    for kind in KINDS:
        old=before[kind]["generation"]
        fresh=_generation(uuid.uuid4().hex)
        if fresh==old:
            raise ValueError("Local recovery generation did not advance")
        phase="idle" if before[kind]["reference"] is None else "spent"
        changed=conn.execute("UPDATE local_write_recovery SET generation=?,phase=? WHERE kind=? AND generation=?",
                             (fresh,phase,kind,old)).rowcount
        if changed!=1:
            raise ValueError("Local recovery restore fence changed")
        before[kind]["generation"]=fresh
        before[kind]["phase"]=phase
    if read_locked(conn)!=before:
        raise ValueError("Restored local recovery inventory changed")


@contextmanager
def fenced_database_write(conn,kind,reference,*,generation,admitted_at):
    """Staged fence for trusted, short database-only mutation bodies.

    Owns the immediate transaction. The body must not commit, roll back,
    replace the connection, launch external work or alter journal records.
    Consumes an admission before the body; a failed body cannot be replayed.
    This is not a permission check, receipt or retry mechanism.
    """
    if conn.in_transaction:
        raise ValueError("Fenced write requires idle connection")
    if kind not in KINDS or not isinstance(reference,dict):
        raise ValueError("Invalid local recovery fence")
    _generation(generation)
    _epoch(admitted_at)
    raw=drafts._json(reference)
    expected={"generation":generation,"reference":_reference(kind,raw),
              "reference_sha256":drafts._digest(raw),"admitted_at":admitted_at,"phase":"ready"}
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if read_locked(conn)[kind]!=expected:
            raise ValueError("Local recovery admission unavailable")
        changed=conn.execute("UPDATE local_write_recovery SET phase='spent' WHERE kind=? AND generation=? AND phase='ready'",
                             (kind,generation)).rowcount
        expected["phase"]="spent"
        if changed!=1 or read_locked(conn)[kind]!=expected:
            raise ValueError("Local recovery admission changed")
    # A crash or failed lock acquisition from here on retains a spent intent.
    conn.execute("BEGIN IMMEDIATE")
    try:
        before=read_locked(conn)
        if before[kind]!=expected:
            raise ValueError("Local recovery fence changed")
        yield conn
        if not conn.in_transaction or read_locked(conn)!=before:
            raise ValueError("Local recovery inventory changed during write")
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
