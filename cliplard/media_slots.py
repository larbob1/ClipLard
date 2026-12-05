"""Database-scoped admission reservations for synchronous media CLI work."""
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import shutil
import tempfile
import time
from uuid import uuid4

from .resources import admission, sample_resources
from .settings import read_settings


class ResourceDeferred(ValueError):
    def __init__(self,reasons):
        self.reasons=tuple(reasons)
        super().__init__("Media admission deferred")


def reservation_counts(conn,now):
    """Count reservations and active discovery leases in one SQL snapshot."""
    return conn.execute("""SELECT
        (SELECT COUNT(*) FROM media_slots),
        (SELECT COUNT(*) FROM jobs WHERE state='running' AND lease_until>?)""",
        (now,)).fetchone()


def reservation_diagnostics(conn,now):
    """Read-only reservation counts, including slots without a queue link.

    Unlinked does not imply abandoned. Keep this diagnostic separate from
    the admission hot path, which needs only reservation_counts().
    """
    return conn.execute("""SELECT COUNT(*),
        (SELECT COUNT(*) FROM jobs WHERE state='running' AND lease_until>?),
        COUNT(CASE WHEN NOT EXISTS(SELECT 1 FROM media_tasks t WHERE t.slot_id=s.id)
            AND NOT EXISTS(SELECT 1 FROM crop_generation_tasks t WHERE t.slot_id=s.id)
            AND NOT EXISTS(SELECT 1 FROM long_transcription_windows w WHERE w.slot_id=s.id)
            THEN 1 END)
        FROM media_slots s""",(now,)).fetchone()


def running_count(conn,now):
    slots,leased=reservation_counts(conn,now)
    return slots+leased


def sample_media(data_dir,*,destination=None,nvidia_smi=None,gaming=None,idle=None,gpu_temperature_c=None):
    sample=sample_resources(data_dir,nvidia_smi=nvidia_smi,gaming=gaming,idle=idle,gpu_temperature_c=gpu_temperature_c)
    free=[sample.free_disk_bytes]
    volumes=[Path(tempfile.gettempdir())]
    if destination is not None:
        volumes.append(Path(destination).expanduser().parent)
    for volume in volumes:
        try:
            free.append(shutil.disk_usage(volume).free)
        except OSError:
            free.append(None)
    return replace(sample,free_disk_bytes=None if None in free else min(free))


@contextmanager
def media_slot(conn,kind,sample,*,requires_gpu=False,memory_estimate=None,max_gpu_temperature_c=None,clock=time.time):
    """Reserve before work and release after transaction completion.

    No expiry: a stopped process can leave a slot until explicit recovery.
    This prevents an inference with unknown runtime from silently losing its
    reservation. CLI callers must not leave subprocesses running on return.
    """
    if conn.in_transaction or kind not in ("render","transcribe","inspect"):
        raise ValueError("Invalid media reservation request")
    token=uuid4().hex
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        now=int(clock())
        result=admission(read_settings(conn),sample,running=running_count(conn,now),
                         requires_gpu=requires_gpu,memory_estimate=memory_estimate,
                         max_gpu_temperature_c=max_gpu_temperature_c)
        if not result["allowed"]:
            raise ResourceDeferred(result["reasons"])
        conn.execute("INSERT INTO media_slots VALUES (?,?,?)",(token,kind,now))
    try:
        yield
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        with conn:
            conn.execute("DELETE FROM media_slots WHERE id=?",(token,))


def list_slots(conn):
    return [dict(zip(("id","kind","started_at"),row)) for row in conn.execute(
        "SELECT id,kind,started_at FROM media_slots ORDER BY started_at,id")]


def clear_stopped_slot(conn,slot_id,*,confirmed=False):
    """Administrative recovery only after all associated processes stopped."""
    if confirmed is not True or conn.in_transaction:
        raise ValueError("Explicit stopped-worker confirmation required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM media_tasks WHERE slot_id=?",(slot_id,)).fetchone():
            raise ValueError("Recover the associated media task instead")
        if conn.execute("SELECT 1 FROM long_transcription_windows WHERE slot_id=?",(slot_id,)).fetchone():
            raise ValueError("Recover the associated transcription window instead")
        if conn.execute("SELECT 1 FROM crop_generation_tasks WHERE slot_id=?",(slot_id,)).fetchone():
            raise ValueError("Recover the associated crop generation task instead")
        if conn.execute("DELETE FROM media_slots WHERE id=?",(slot_id,)).rowcount!=1:
            raise ValueError("Unknown media slot")
    return {"cleared":True}
