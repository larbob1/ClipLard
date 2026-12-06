"""Six-kind durable recovery inventory installed by migrations 46–49.

Fixed desktop CLI metadata, translation, mock draft and reservation writers
use durable admission; ordinary legacy/domain writers are idle-guarded.
Acknowledgement uses the bounded local command and desktop review interface.
"""
from contextlib import contextmanager
import uuid

from . import desktop_metadata_recovery, desktop_translation_recovery, desktop_draft_recovery, desktop_slot_recovery
from .desktop_validation import parse_request
from . import publication_drafts as drafts
from .crop_plans import _hex
from .scheduler_config import _epoch

KINDS=("metadata","subtitle")
# KINDS is the original revision-only set used by historical migrations
# and the current revision executor; KINDS_49 is the active inventory.
KINDS_48=KINDS+("draft","reservation")
# Six installed slots; only the first four have durable desktop admission.
KINDS_49=KINDS_48+("timeline","caption")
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


DDL_48=DDL.replace("kind IN ('metadata','subtitle')","kind IN ('metadata','subtitle','draft','reservation')")
DDL_49=DDL_48.replace("kind IN ('metadata','subtitle','draft','reservation')",
                     "kind IN ('metadata','subtitle','draft','reservation','timeline','caption')")


def _generation(value):
    if not isinstance(value,str) or len(value)!=32 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Invalid local recovery generation")
    return value


def _reference(kind,raw):
    if kind=="metadata":
        value=desktop_metadata_recovery._request(raw)
    elif kind=="subtitle":
        value=desktop_translation_recovery._request(raw)
    elif kind=="draft":
        value=desktop_draft_recovery._request(parse_request(raw,MAX_REFERENCE))
    elif kind=="reservation":
        value=desktop_slot_recovery._request(parse_request(raw,MAX_REFERENCE))
    elif kind=="timeline":
        from . import desktop_timeline_recovery
        value=desktop_timeline_recovery._request(raw)
    elif kind=="caption":
        from . import desktop_caption_recovery
        value=desktop_caption_recovery._request(raw)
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
    upgrade_48_locked(conn)
    upgrade_49_locked(conn)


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
    read_locked(conn,expanded=False,six_kind=False)


def upgrade_48_locked(conn):
    """Expand schema 47 to 48, preserving exact historical evidence."""
    if not conn.in_transaction:
        raise ValueError("Journal upgrade requires migration transaction")
    old=_read_state(conn,legacy=False)
    _expand_locked(conn,old,KINDS_48,DDL_48,expanded=True)


def upgrade_49_locked(conn):
    """Expand schema 48 to 49 within the caller's migration transaction.

    Preserve existing references, digests and admitted times, rotate every
    generation, conservatively mark unresolved intents spent and create
    idle timeline/caption slots. Caller owns transaction and version update.
    """
    if not conn.in_transaction:
        raise ValueError("Journal upgrade requires migration transaction")
    old=_read_state(conn,legacy=False,expanded=True)
    _expand_locked(conn,old,KINDS_49,DDL_49,expanded=True,six_kind=True)


def _expand_locked(conn,old,kinds,ddl,*,expanded,six_kind=False):
    previous={record["generation"] for record in old.values()}
    next_records={}
    for kind in kinds:
        generation=_generation(uuid.uuid4().hex)
        if generation in previous or any(r["generation"]==generation for r in next_records.values()):
            raise ValueError("Local recovery generation did not advance")
        if kind in old:
            record={**old[kind],"generation":generation,
                    "phase":"idle" if old[kind]["reference"] is None else "spent"}
        else:
            record={"generation":generation,"reference":None,"reference_sha256":None,
                    "admitted_at":None,"phase":"idle"}
        next_records[kind]=record
    conn.execute("DROP TABLE local_write_recovery")
    conn.execute(ddl)
    for kind,record in next_records.items():
        reference=record["reference"]
        conn.execute("INSERT INTO local_write_recovery VALUES (?,?,?,?,?,?)",
                     (kind,record["generation"],None if reference is None else drafts._json(reference),
                      record["reference_sha256"],record["admitted_at"],record["phase"]))
    if _read_state(conn,legacy=False,expanded=expanded,six_kind=six_kind)!=next_records:
        raise ValueError("Expanded journal inventory changed")


def read_locked(conn,*,expanded=True,six_kind=None):
    """Validate the exact selected inventory in one transaction."""
    six_kind=expanded if six_kind is None else six_kind
    if not conn.in_transaction:
        raise ValueError("Journal inventory requires active transaction")
    return _read_state(conn,legacy=False,expanded=expanded,six_kind=six_kind)


def require_idle_writer_locked(conn,kind):
    """Reject ordinary writes while a supported intent remains unresolved.

    Caller must already own BEGIN IMMEDIATE and retain it through the
    mutation. Validate all six slots, even when another kind is requested.
    This is exclusion only, not durable admission or a receipt.
    """
    if kind not in KINDS:
        raise ValueError("Unsupported local recovery writer")
    if read_locked(conn)[kind]["phase"]!="idle":
        raise ValueError("Local recovery slot unavailable; review unresolved intent")


def require_pair_writer_locked(conn,kind):
    """Guard ordinary mock pair writers in the exact schema inventory."""
    if not conn.in_transaction or kind not in ("draft","reservation"):
        raise ValueError("Invalid pair writer transaction")
    version=conn.execute("PRAGMA user_version").fetchone()[0]
    if version not in (48,49):
        raise ValueError("Unsupported pair writer schema")
    if read_locked(conn,six_kind=version==49)[kind]["phase"]!="idle":
        raise ValueError("Local recovery slot unavailable; review unresolved intent")


def require_authoring_writer_locked(conn,kind):
    """Guard timeline/caption writes; schema 49 adds their own idle slots.

    Caller retains the immediate lock through mutation. Schema 48 still
    validates all four existing slots, but has no timeline/caption intent.
    Never fall back from a corrupt or mismatched schema 49 inventory.
    """
    if not conn.in_transaction or kind not in ("timeline","caption"):
        raise ValueError("Invalid authoring writer transaction")
    version=conn.execute("PRAGMA user_version").fetchone()[0]
    if version==48:
        read_locked(conn,six_kind=False)
        return
    if version!=49:
        raise ValueError("Unsupported authoring writer schema")
    if read_locked(conn,six_kind=True)[kind]["phase"]!="idle":
        raise ValueError("Local recovery slot unavailable; review unresolved intent")


def read_state(conn,*,six_kind=True):
    """Validate exact schema and bounded inventory; no logical write."""
    return _read_state(conn,legacy=False,expanded=True,six_kind=six_kind)


def _read_state(conn,*,legacy,expanded=False,six_kind=False):
    if (legacy and expanded) or (six_kind and (legacy or not expanded)):
        raise ValueError("Invalid journal schema selection")
    kinds=KINDS_49 if six_kind else KINDS_48 if expanded else KINDS
    ddl=DDL_49 if six_kind else DDL_48 if expanded else DDL_46 if legacy else DDL
    schema=conn.execute("SELECT type,sql FROM sqlite_schema WHERE name=?", (TABLE,)).fetchall()
    if schema!=[("table",ddl)]:
        raise ValueError("Invalid local recovery table structure")
    rows=conn.execute("""SELECT kind,generation,
        CASE WHEN typeof(reference_json)='text' AND length(CAST(reference_json AS BLOB))<=1024
             THEN reference_json END,reference_sha256,admitted_at,reference_json IS NULL
        """+(",NULL" if legacy else ",phase")+" FROM local_write_recovery ORDER BY kind LIMIT ?",(len(kinds)+1,)).fetchall()
    if len(rows)!=len(kinds) or {row[0] for row in rows}!=set(kinds):
        raise ValueError("Incomplete local recovery inventory")
    records={}
    generations=set()
    for kind,generation,raw,digest,admitted,empty,phase in rows:
        _generation(generation)
        if generation in generations:
            raise ValueError("Duplicate local recovery generation")
        generations.add(generation)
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


def inspect(conn,*,expanded=True,six_kind=None):
    """Read-only logical observation; does not initialize or grant authority."""
    if conn.in_transaction:
        raise ValueError("Journal inspection requires idle connection")
    with conn:
        conn.execute("BEGIN")
        return read_locked(conn,expanded=expanded,six_kind=six_kind)


def _admit_locked(conn,kind,reference,*,expected_generation,admitted_at,expanded=True,six_kind=None):
    """Insert a new intent in the caller's existing immediate transaction."""
    six_kind=expanded if six_kind is None else six_kind
    if not conn.in_transaction:
        raise ValueError("Journal admission requires active transaction")
    if kind not in (KINDS_49 if six_kind else KINDS_48 if expanded else KINDS) or not isinstance(reference,dict):
        raise ValueError("Invalid local recovery admission")
    _generation(expected_generation)
    _epoch(admitted_at)
    raw=drafts._json(reference)
    _reference(kind,raw)
    digest=drafts._digest(raw)
    before=read_locked(conn,expanded=expanded,six_kind=six_kind)
    current=before[kind]
    if current["generation"]!=expected_generation or current["reference"] is not None:
        raise ValueError("Local recovery slot unavailable")
    generation=_generation(uuid.uuid4().hex)
    if generation in {record["generation"] for record in before.values()}:
        raise ValueError("Local recovery generation did not advance")
    changed=conn.execute("""UPDATE local_write_recovery
        SET generation=?,reference_json=?,reference_sha256=?,admitted_at=?,phase='ready'
        WHERE kind=? AND generation=? AND phase='idle' AND reference_json IS NULL""",
        (generation,raw,digest,admitted_at,kind,expected_generation)).rowcount
    if changed!=1:
        raise ValueError("Local recovery admission changed")
    return read_locked(conn,expanded=expanded,six_kind=six_kind)[kind]


def admit(conn,kind,reference,*,expected_generation,admitted_at,expanded=True,six_kind=None):
    """Commit one unresolved intent. Never executes or authorizes a mutation."""
    if conn.in_transaction:
        raise ValueError("Journal admission requires idle connection")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        return _admit_locked(conn,kind,reference,expected_generation=expected_generation,
                             admitted_at=admitted_at,expanded=expanded,six_kind=six_kind)


def rotate_restored_locked(conn,*,expanded=True,six_kind=None):
    """Fence stale references in a new restored copy; preserve unresolved intent."""
    six_kind=expanded if six_kind is None else six_kind
    before=read_locked(conn,expanded=expanded,six_kind=six_kind)
    previous={r["generation"] for r in before.values()}
    used=set()
    for kind in (KINDS_49 if six_kind else KINDS_48 if expanded else KINDS):
        old=before[kind]["generation"]
        fresh=_generation(uuid.uuid4().hex)
        if fresh in previous or fresh in used:
            raise ValueError("Local recovery generation did not advance")
        used.add(fresh)
        phase="idle" if before[kind]["reference"] is None else "spent"
        changed=conn.execute("UPDATE local_write_recovery SET generation=?,phase=? WHERE kind=? AND generation=?",
                             (fresh,phase,kind,old)).rowcount
        if changed!=1:
            raise ValueError("Local recovery restore fence changed")
        before[kind]["generation"]=fresh
        before[kind]["phase"]=phase
    if read_locked(conn,expanded=expanded,six_kind=six_kind)!=before:
        raise ValueError("Restored local recovery inventory changed")


@contextmanager
def fenced_database_write(conn,kind,reference,*,generation,admitted_at,expanded=True,six_kind=None):
    """Staged fence for trusted, short database-only mutation bodies.

    Owns the immediate transaction. The body must not commit, roll back,
    replace the connection, launch external work or alter journal records.
    Consumes an admission before the body; a failed body cannot be replayed.
    This is not a permission check, receipt or retry mechanism.
    """
    if conn.in_transaction:
        raise ValueError("Fenced write requires idle connection")
    six_kind=expanded if six_kind is None else six_kind
    if kind not in (KINDS_49 if six_kind else KINDS_48 if expanded else KINDS) or not isinstance(reference,dict):
        raise ValueError("Invalid local recovery fence")
    _generation(generation)
    _epoch(admitted_at)
    raw=drafts._json(reference)
    expected={"generation":generation,"reference":_reference(kind,raw),
              "reference_sha256":drafts._digest(raw),"admitted_at":admitted_at,"phase":"ready"}
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if read_locked(conn,expanded=expanded,six_kind=six_kind)[kind]!=expected:
            raise ValueError("Local recovery admission unavailable")
        changed=conn.execute("UPDATE local_write_recovery SET phase='spent' WHERE kind=? AND generation=? AND phase='ready'",
                             (kind,generation)).rowcount
        expected["phase"]="spent"
        if changed!=1 or read_locked(conn,expanded=expanded,six_kind=six_kind)[kind]!=expected:
            raise ValueError("Local recovery admission changed")
    # A crash or failed lock acquisition from here on retains a spent intent.
    conn.execute("BEGIN IMMEDIATE")
    try:
        before=read_locked(conn,expanded=expanded,six_kind=six_kind)
        if before[kind]!=expected:
            raise ValueError("Local recovery fence changed")
        yield conn
        if not conn.in_transaction or read_locked(conn,expanded=expanded,six_kind=six_kind)!=before:
            raise ValueError("Local recovery inventory changed during write")
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


MAX_REVIEW_AGE=300


def _review_locked(conn,kind,now,*,expanded=True,six_kind=None):
    six_kind=expanded if six_kind is None else six_kind
    if kind not in (KINDS_49 if six_kind else KINDS_48 if expanded else KINDS):
        raise ValueError("Unsupported local recovery kind")
    _epoch(now)
    record=read_locked(conn,expanded=expanded,six_kind=six_kind)[kind]
    if record["reference"] is None or now<record["admitted_at"]:
        raise ValueError("Local recovery review unavailable")
    if kind=="timeline":
        from . import desktop_timeline_recovery as reader
    elif kind=="caption":
        from . import desktop_caption_recovery as reader
    else:
        reader={"metadata":desktop_metadata_recovery,"subtitle":desktop_translation_recovery,
                "draft":desktop_draft_recovery,"reservation":desktop_slot_recovery}[kind]
    observation=reader.observe_locked(conn,record["reference"],now)
    return {"schema_version":1,"kind":kind,"generation":record["generation"],
            "phase":record["phase"],"admitted_at":record["admitted_at"],
            "reference_sha256":record["reference_sha256"],"observation":observation}


def review_intent(conn,kind,*,now,expanded=True,six_kind=None):
    """Read a journal-bound recorded-only observation, not a write receipt."""
    if conn.in_transaction:
        raise ValueError("Local recovery review requires idle connection")
    with conn:
        conn.execute("BEGIN")
        review=_review_locked(conn,kind,now,expanded=expanded,six_kind=six_kind)
        return {**review,"review_sha256":drafts._digest(drafts._json(review))}


def acknowledge_intent(conn,kind,*,generation,reviewed_at,review_sha256,confirmed,now=None,clock=None,expanded=True,six_kind=None):
    """Clear only the exact explicitly reviewed unchanged observation.

    The immediate transaction serializes with fenced DB writers. If clearing
    wins before a claimed writer begins its body, its generation is stale.
    Acknowledgement is not attribution, verification, or retry permission.
    No external/file mutation is covered by this internal primitive.
    """
    six_kind=expanded if six_kind is None else six_kind
    if conn.in_transaction:
        raise ValueError("Local recovery acknowledgement requires idle connection")
    if kind not in (KINDS_49 if six_kind else KINDS_48 if expanded else KINDS) or confirmed is not True or not _hex(review_sha256):
        raise ValueError("Invalid local recovery acknowledgement")
    _generation(generation)
    _epoch(reviewed_at)
    if clock is None:
        _epoch(now)
    elif now is not None or not callable(clock):
        raise ValueError("Invalid recovery clock")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        # Production callers obtain time only after acquiring the write lock.
        current_time=_epoch(int(clock())) if clock is not None else now
        if not reviewed_at<=current_time<=reviewed_at+MAX_REVIEW_AGE:
            raise ValueError("Local recovery review expired")
        before=read_locked(conn,expanded=expanded,six_kind=six_kind)
        current=before[kind]
        if current["generation"]!=generation or current["reference"] is None or reviewed_at<current["admitted_at"]:
            raise ValueError("Local recovery generation changed")
        fresh=_review_locked(conn,kind,current_time,expanded=expanded,six_kind=six_kind)
        # Recompute every evidence field from current storage; only the review
        # clock is normalized, since advancing time alone is not evidence drift.
        fresh["observation"]["observed_at"]=reviewed_at
        if drafts._digest(drafts._json(fresh))!=review_sha256:
            raise ValueError("Local recovery observation changed")
        next_generation=_generation(uuid.uuid4().hex)
        if next_generation in {record["generation"] for record in before.values()}:
            raise ValueError("Local recovery generation did not advance")
        changed=conn.execute("""UPDATE local_write_recovery
            SET generation=?,reference_json=NULL,reference_sha256=NULL,admitted_at=NULL,phase='idle'
            WHERE kind=? AND generation=? AND phase=? AND reference_sha256=?""",
            (next_generation,kind,generation,current["phase"],current["reference_sha256"])).rowcount
        before[kind]={"generation":next_generation,"reference":None,"reference_sha256":None,
                      "admitted_at":None,"phase":"idle"}
        if changed!=1 or read_locked(conn,expanded=expanded,six_kind=six_kind)!=before:
            raise ValueError("Local recovery acknowledgement changed")
        return {"kind":kind,"generation":next_generation,"acknowledged":True,
                "write_attempt_verified":False,"retry_authorized":False,"publishing_enabled":False}
