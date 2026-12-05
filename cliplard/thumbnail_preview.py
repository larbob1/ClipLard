"""Bounded local still previews. No network, filesystem URL or persistent cache."""
from dataclasses import dataclass
from collections import OrderedDict
from pathlib import Path
import hashlib
import math
import struct
import time
import zlib
from uuid import uuid4

from .timeline_editor import _base
from .processing_input import verified_input
from .media_tools import _input,_tool,_run,probe_snapshot
from .media_slots import media_slot

WIDTH,HEIGHT=320,180
RGB_BYTES=WIDTH*HEIGHT*3
MAX_PNG=RGB_BYTES+4096
TTL_SECONDS=120
MAX_ENTRIES=16


def _png(rgb):
    """Encode exactly one fixed-size RGB frame without image parser dependencies."""
    if not isinstance(rgb,bytes) or len(rgb)!=RGB_BYTES:
        raise ValueError("Incomplete thumbnail frame")
    def chunk(kind,data):
        return (struct.pack(">I",len(data))+kind+data+
                struct.pack(">I",zlib.crc32(kind+data)&0xffffffff))
    stride=WIDTH*3
    scanlines=b"".join(b"\0"+rgb[i:i+stride] for i in range(0,len(rgb),stride))
    payload=(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",WIDTH,HEIGHT,8,2,0,0,0))+
             chunk(b"IDAT",zlib.compress(scanlines,6))+chunk(b"IEND",b""))
    if len(payload)>MAX_PNG:
        raise ValueError("Thumbnail exceeds size limit")
    return payload


def _frame(ffmpeg,snapshot,at_ms):
    if type(at_ms) is not int or at_ms<0:
        raise ValueError("Invalid frame time")
    return _run([_tool(ffmpeg),"-hide_banner","-v","error","-nostdin","-ss",f"{at_ms/1000:.3f}",
                 *_input(snapshot),"-map","0:V:0","-an","-sn","-dn","-frames:v","1",
                 "-vf","scale=320:180:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                       "pad=320:180:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
                 "-threads","1","-c:v","rawvideo","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],
                15,RGB_BYTES)


@dataclass(frozen=True)
class _Entry:
    campaign_id: str
    candidate_id: str
    base_sha256: str
    at_ms: int
    expires: float
    sha256: str
    payload: bytes


class ThumbnailCache:
    """Process-local bounded LRU cache. Use a single owning worker/thread.

    An opaque token is not authorization. The caller must supply campaign and
    candidate context; every read revalidates current processing eligibility.
    """
    def __init__(self,*,monotonic=time.monotonic):
        self._entries=OrderedDict()
        self._monotonic=monotonic

    def _expire(self):
        now=self._monotonic()
        for key,entry in list(self._entries.items()):
            if now>=entry.expires:
                del self._entries[key]
        return now

    def create(self,conn,campaign_id,candidate_id,at_ms,sample,ffmpeg,ffprobe,*,clock=time.time):
        if conn.in_transaction or type(at_ms) is not int:
            raise ValueError("Invalid preview request")
        row,base=_base(conn,campaign_id,candidate_id,clock)
        if not row["start_ms"]<=at_ms<row["end_ms"]:
            raise ValueError("Preview outside approved interval")
        path=Path(conn.execute("SELECT path FROM transcripts WHERE id=? AND campaign_id=?",
                               (row["transcript_id"],campaign_id)).fetchone()[0])
        with media_slot(conn,"inspect",sample,clock=clock):
            with verified_input(conn,campaign_id,path,clock=clock) as snapshot:
                with snapshot.open("rb") as stream:
                    if hashlib.file_digest(stream,"sha256").hexdigest()!=row["source_sha256"]:
                        raise ValueError("Snapshot provenance changed")
                info=probe_snapshot(ffprobe,snapshot)
                if not math.isfinite(info.duration_seconds) or at_ms>=info.duration_seconds*1000:
                    raise ValueError("Preview outside media coverage")
                payload=_png(_frame(ffmpeg,snapshot,at_ms))
                if _base(conn,campaign_id,candidate_id,clock)!=(row,base):
                    raise ValueError("Preview provenance changed")
        now=self._expire()
        token=uuid4().hex
        digest=hashlib.sha256(payload).hexdigest()
        self._entries[token]=_Entry(campaign_id,candidate_id,base,at_ms,now+TTL_SECONDS,digest,payload)
        while len(self._entries)>MAX_ENTRIES:
            self._entries.popitem(last=False)
        return {"token":token,"at_ms":at_ms,"width":WIDTH,"height":HEIGHT,
                "mime_type":"image/png","sha256":digest,"ttl_seconds":TTL_SECONDS,
                "publishing_enabled":False}

    def read(self,conn,campaign_id,candidate_id,token,*,clock=time.time):
        if conn.in_transaction or not isinstance(token,str) or len(token)!=32:
            raise ValueError("Invalid preview lookup")
        self._expire()
        entry=self._entries.get(token)
        if entry is None or (entry.campaign_id,entry.candidate_id)!=(campaign_id,candidate_id):
            raise ValueError("Preview unavailable")
        try:
            row,base=_base(conn,campaign_id,candidate_id,clock)
            if (base!=entry.base_sha256 or not row["start_ms"]<=entry.at_ms<row["end_ms"]
                    or not isinstance(entry.payload,bytes) or not 0<len(entry.payload)<=MAX_PNG
                    or hashlib.sha256(entry.payload).hexdigest()!=entry.sha256):
                raise ValueError("Preview stale or corrupted")
        except (ValueError,OSError):
            self._entries.pop(token,None)
            raise
        if self._monotonic()>=entry.expires:
            self._entries.pop(token,None)
            raise ValueError("Preview expired")
        self._entries.move_to_end(token)
        return entry.payload

    def clear(self):
        """Discard ephemeral cache references; never delete source files."""
        self._entries.clear()
