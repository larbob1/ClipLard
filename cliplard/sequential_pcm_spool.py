"""Private bounded sequential PCM storage prototype; no decoder or worker hook.

The caller owns the verified input, process lifecycle, permission fences and
resource reservation. This context never persists reusable audio. Exact byte
coverage is not a source-timeline or runtime attestation.
"""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import tempfile

from .long_execution_receipt import PCM_BYTES_PER_MS,MAX_AUDIO_MS
from .processing_input import require_disk_space
from .segmented_audio import AudioWindow

MAX_SPOOL_BYTES=MAX_AUDIO_MS*PCM_BYTES_PER_MS
MAX_CHUNK_BYTES=65536


def _expected(duration_ms,byte_budget):
    if (type(duration_ms) is not int or not 1<=duration_ms<=MAX_AUDIO_MS
            or type(byte_budget) is not int or not 1<=byte_budget<=MAX_SPOOL_BYTES):
        raise ValueError("Invalid sequential PCM spool bounds")
    expected=duration_ms*PCM_BYTES_PER_MS
    if expected>byte_budget:
        raise ValueError("Sequential PCM spool exceeds explicit byte budget")
    return expected


class _Reference:
    """Context-owned descriptor; synchronous single-owner reads only."""
    def __init__(self,stream,duration_ms,digest):
        self._stream=stream
        self._duration_ms=duration_ms
        self._digest=digest
        self._signature=self._stat()

    def _stat(self):
        if self._stream.closed:
            raise ValueError("Sequential PCM spool is closed")
        s=os.fstat(self._stream.fileno())
        return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns

    def _check(self):
        if self._stat()!=self._signature:
            raise ValueError("Sequential PCM spool changed")

    def identity(self):
        self._check()
        return {"pcm_sha256":self._digest,"pcm_size_bytes":self._duration_ms*PCM_BYTES_PER_MS}

    def window(self,window):
        if not isinstance(window,AudioWindow) or window.end_ms>self._duration_ms:
            raise ValueError("Window exceeds sequential PCM spool")
        self._check()
        self._stream.seek(window.start_ms*PCM_BYTES_PER_MS)
        expected=window.duration_ms*PCM_BYTES_PER_MS
        pcm=self._stream.read(expected)
        if len(pcm)!=expected:
            raise ValueError("Sequential PCM spool read incomplete")
        self._check()
        return pcm


@contextmanager
def spool_reference(chunks,duration_ms,*,byte_budget):
    """Consume an already owned bounded byte stream and yield a sealed reference.

    Chunks must be nonempty bytes of at most 64 KiB. Odd chunk boundaries
    are legal; total PCM length must match exactly. No partially written
    reference is yielded. The private temporary directory and descriptor
    are cleaned on normal or exceptional context exit. This is not crash
    erasure, filesystem isolation against the same user, or a disk quota.
    """
    expected=_expected(duration_ms,byte_budget)
    with tempfile.TemporaryDirectory(prefix="cliplard-pcm-spool-") as tmp:
        require_disk_space(tmp,expected)
        # Explicitly private directory, fixed exclusive file, never returned
        # to callers. Keep the descriptor open for the entire review.
        with (Path(tmp)/"reference.pcm").open("x+b") as stream:
            digest=hashlib.sha256()
            size=0
            for chunk in chunks:
                if type(chunk) is not bytes or not 1<=len(chunk)<=MAX_CHUNK_BYTES:
                    raise ValueError("Invalid sequential PCM spool chunk")
                if size+len(chunk)>expected:
                    raise ValueError("Sequential PCM spool output exceeded limit")
                if stream.write(chunk)!=len(chunk):
                    raise ValueError("Sequential PCM spool write incomplete")
                digest.update(chunk)
                size+=len(chunk)
            if size!=expected:
                raise ValueError("Sequential PCM spool output incomplete")
            stream.flush()
            if os.fstat(stream.fileno()).st_size!=expected:
                raise ValueError("Sequential PCM spool size differs")
            yield _Reference(stream,duration_ms,digest.hexdigest())
