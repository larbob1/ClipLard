"""Temporary verified inputs for future local-only media processing.

This is not a sandbox against malicious processes running as the same OS user.
Callers must use the yielded snapshot, not reopen the original, and recheck
permission before committing derived outputs. No media decoder is invoked here.
"""
from contextlib import contextmanager
import hashlib
import shutil
import stat
from pathlib import Path
import tempfile
import time

from .campaigns import get_campaign
from .eligibility import local_processing_eligibility
from .discovery import VIDEO_SUFFIXES

DEFAULT_MAX_BYTES = 2 * 1024**3
DISK_RESERVE_BYTES = 64 * 1024**2


def require_disk_space(directory,required_bytes):
    if type(required_bytes) is not int or required_bytes<0:
        raise ValueError("Invalid disk-space requirement")
    try:
        free=shutil.disk_usage(directory).free
    except OSError as exc:
        raise ValueError("Media disk space unavailable") from exc
    if free<required_bytes+DISK_RESERVE_BYTES:
        raise ValueError("Insufficient media disk space")


def _permission(conn, campaign_id, path):
    return conn.execute("""SELECT sha256,recorded_at,expires_at,revoked,evidence
        FROM local_permissions WHERE campaign_id=? AND path=?""",
        (campaign_id, str(path))).fetchone()


@contextmanager
def verified_input(conn, campaign_id, path, *, max_bytes=DEFAULT_MAX_BYTES, clock=time.time):
    """Copy exactly the permitted bytes into a private temporary directory.

    Requires an idle connection and resumed campaign. Temporary copies are
    removed on normal or exceptional context exit. No publication permission.
    """
    with _verified_input_observed(conn,campaign_id,path,max_bytes=max_bytes,clock=clock) as (snapshot,_):
        yield snapshot


@contextmanager
def _verified_input_observed(conn,campaign_id,path,*,max_bytes=DEFAULT_MAX_BYTES,clock=time.time):
    """Yield the verified copy and its actual copied-byte identity.

    Internal evidence capture only; not attestation of subsequent file reads.
    No additional source read or caller-supplied fingerprint.
    """
    if conn.in_transaction:
        raise ValueError("Processing input requires an idle connection")
    if type(max_bytes) is not int or max_bytes < 1:
        raise ValueError("Invalid input size limit")
    path = Path(path)
    if path.suffix.lower() not in VIDEO_SUFFIXES:
        raise ValueError("Unsupported media extension")
    if get_campaign(conn, campaign_id).paused:
        raise ValueError("Campaign paused")
    # Reject oversized inputs before the eligibility check hashes the source.
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected regular media file")
    if info.st_size > max_bytes:
        raise ValueError("Media exceeds input size limit")
    if local_processing_eligibility(conn,campaign_id,path,now=int(clock())) != "eligible":
        raise ValueError("Media not eligible for local processing")
    permission = _permission(conn,campaign_id,path)
    if permission is None or permission[3]:
        raise ValueError("Permission unavailable")
    expected_size=path.stat().st_size
    if expected_size > max_bytes:
        raise ValueError("Media exceeds input size limit")
    with tempfile.TemporaryDirectory(prefix="cliplard-input-") as directory:
        # Canonicalize only the newly created private directory before
        # constructing the exclusive snapshot path. Windows TEMP may use
        # short-name aliases; strict source and snapshot checks remain intact.
        root = Path(directory).resolve(strict=True)
        require_disk_space(root,expected_size)
        snapshot = root / ("input" + path.suffix.lower())
        digest = hashlib.sha256()
        copied = 0
        with path.open("rb") as source, snapshot.open("xb") as output:
            while copied < expected_size:
                chunk = source.read(min(expected_size - copied, 1024 * 1024))
                if not chunk:
                    raise ValueError("Copied media does not match recorded permission")
                copied += len(chunk)
                digest.update(chunk)
                output.write(chunk)
            if source.read(1):
                raise ValueError("Media exceeds input size limit")
        copied_sha256=digest.hexdigest()
        if copied!=expected_size or copied_sha256 != permission[0]:
            raise ValueError("Copied media does not match recorded permission")
        if (get_campaign(conn,campaign_id).paused or
                local_processing_eligibility(conn,campaign_id,path,now=int(clock())) != "eligible" or
                _permission(conn,campaign_id,path) != permission):
            raise ValueError("Permission or media changed during preparation")
        yield snapshot,{"source_sha256":copied_sha256,"source_size_bytes":copied}
