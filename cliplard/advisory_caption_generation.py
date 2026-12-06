"""Constant-size revision generation fence, installed by migration 44.

The internal removal transaction must rotate the generation atomically with the
exact row removal. All save and removal confirmation paths must require the
same generation. Save confirmations bind this generation; explicit CLI removal exists; no desktop removal route is enabled.
"""
import secrets

from .advisory_edit_recipe import _hex

# One row and at most one historical removal receipt per database. The receipt
# is a selection hash, not a caption, permanent tombstone or erasure proof.
DDL="""CREATE TABLE advisory_caption_generation (
    id INTEGER PRIMARY KEY CHECK(id=1),
    generation TEXT NOT NULL CHECK(typeof(generation)='text' AND length(generation)=64
        AND length(CAST(generation AS BLOB))=64 AND generation NOT GLOB '*[^0-9a-f]*'),
    previous_generation TEXT,
    removed_selection_sha256 TEXT,
    CHECK((previous_generation IS NULL AND removed_selection_sha256 IS NULL) OR
        (typeof(previous_generation)='text' AND length(previous_generation)=64
        AND length(CAST(previous_generation AS BLOB))=64 AND previous_generation NOT GLOB '*[^0-9a-f]*'
        AND previous_generation<>generation
        AND typeof(removed_selection_sha256)='text' AND length(removed_selection_sha256)=64
        AND length(CAST(removed_selection_sha256 AS BLOB))=64 AND removed_selection_sha256 NOT GLOB '*[^0-9a-f]*'))
)"""


def new_generation():
    return secrets.token_hex(32)


def _transaction(conn):
    if not conn.in_transaction:
        raise ValueError("Caption generation requires a caller transaction")


def read_locked(conn):
    """Validate singleton shape within the caller's snapshot."""
    _transaction(conn)
    return read_state(conn)


def read_state(conn):
    """One bounded read for snapshot validation; no token is logged."""
    rows=conn.execute("SELECT id,generation,previous_generation,removed_selection_sha256 "
                      "FROM advisory_caption_generation LIMIT 2").fetchall()
    if len(rows)!=1 or rows[0][0]!=1:
        raise ValueError("Missing caption generation state")
    _,current,previous,selection=rows[0]
    if (not _hex(current,64) or
            not ((previous is None and selection is None) or
                 (_hex(previous,64) and previous!=current and _hex(selection,64)))):
        raise ValueError("Invalid caption generation state")
    return current,previous,selection


def require_locked(conn,expected):
    """A caller holding BEGIN IMMEDIATE must check before any write."""
    if not _hex(expected,64):
        raise ValueError("Invalid caption generation selection")
    current,_,_=read_locked(conn)
    if current!=expected:
        raise ValueError("Caption generation changed")


def advance_locked(conn,expected,*,removed_selection_sha256=None):
    """Stage a fresh fence in the caller's writer transaction.

    For a future successful removal, include its generation-bound selection
    digest. For a restored copy, omit it to clear the historical receipt.
    No removal is performed here; the caller owns commit/rollback.
    """
    require_locked(conn,expected)
    if removed_selection_sha256 is not None and not _hex(removed_selection_sha256,64):
        raise ValueError("Invalid caption retirement selection")
    fresh=new_generation()
    if not _hex(fresh,64) or fresh==expected:
        raise ValueError("Invalid new caption generation")
    previous=expected if removed_selection_sha256 is not None else None
    cursor=conn.execute("UPDATE advisory_caption_generation SET generation=?,previous_generation=?,"
                        "removed_selection_sha256=? WHERE id=1 AND generation=?",
                        (fresh,previous,removed_selection_sha256,expected))
    if cursor.rowcount!=1 or read_locked(conn)!=(fresh,previous,removed_selection_sha256):
        raise ValueError("Caption generation update differs")
    return fresh
