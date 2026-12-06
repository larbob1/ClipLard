"""Experimental bounded sequential PCM reference, not an execution authority.

Only for already verified snapshots and a separately established audio timeline.
Exact length does not prove absence of timestamp gaps, correct origin or native
runtime identity. No cache, persistence, worker integration or CLI exposure.
"""
from dataclasses import dataclass

from .long_execution_receipt import PCM_BYTES_PER_MS,pcm_identity
from .media_tools import _input,_tool,_run
from .segmented_audio import AudioWindow

MAX_REFERENCE_MS=600000
MAX_REFERENCE_BYTES=MAX_REFERENCE_MS*PCM_BYTES_PER_MS


def _expected(duration_ms):
    if type(duration_ms) is not int or not 1<=duration_ms<=MAX_REFERENCE_MS:
        raise ValueError("Sequential reference duration exceeds prototype bounds")
    return duration_ms*PCM_BYTES_PER_MS


@dataclass(frozen=True)
class SequentialPCM:
    duration_ms:int
    pcm:bytes

    def __post_init__(self):
        expected=_expected(self.duration_ms)
        if type(self.pcm) is not bytes or len(self.pcm)!=expected:
            raise ValueError("Incomplete or oversized sequential PCM reference")

    def window(self,window):
        if not isinstance(window,AudioWindow) or window.end_ms>self.duration_ms:
            raise ValueError("Window exceeds sequential reference")
        return self.pcm[window.start_ms*PCM_BYTES_PER_MS:window.end_ms*PCM_BYTES_PER_MS]

    def identity(self):
        return pcm_identity(self.pcm,self.duration_ms)


def decode_reference(ffmpeg,snapshot,duration_ms):
    """Decode once from the beginning to EOF, keeping a bounded buffer.

    No input seek, duration trim, padding, truncation or per-window resampler
    restart. Reject both short and long output. Caller owns all permission,
    resource and source-timeline checks. A buffer cap is not a process memory
    cap; the runner may also hold a temporary bytearray copy.
    """
    expected=_expected(duration_ms)
    args=[_tool(ffmpeg),"-hide_banner","-v","error","-nostdin",*_input(snapshot),
          "-map","0:a:0","-vn","-sn","-dn","-ac","1","-ar","16000",
          "-c:a","pcm_s16le","-f","s16le","pipe:1"]
    return SequentialPCM(duration_ms,_run(args,180,expected))
