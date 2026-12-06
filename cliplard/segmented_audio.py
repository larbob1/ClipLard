"""Bounded long-audio window planning and conservative transcript merge.

Internal processing primitives, not a permission grant or a durable worker.
Callers must supply a verified input snapshot and revalidate permission before
and after processing. Existing single-window Transcript remains unchanged.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import tempfile
import wave

from .media_tools import _input,_tool,_run
from .transcription import Transcript,Segment,Word
from .long_execution_receipt import pcm_identity

MAX_TOTAL_MS=7200000
MAX_WINDOW_MS=600000
MAX_WINDOWS=256
MAX_MERGED_SEGMENTS=100000
MAX_MERGED_WORDS=250000
MAX_TEXT_BYTES=8*1024*1024


@dataclass(frozen=True)
class AudioWindow:
    index:int
    start_ms:int
    end_ms:int
    core_start_ms:int
    core_end_ms:int

    def __post_init__(self):
        if (any(type(n) is not int for n in (self.index,self.start_ms,self.end_ms,self.core_start_ms,self.core_end_ms))
                or not 0<=self.index<MAX_WINDOWS
                or not 0<=self.start_ms<=self.core_start_ms<self.core_end_ms<=self.end_ms<=MAX_TOTAL_MS
                or self.end_ms-self.start_ms>MAX_WINDOW_MS):
            raise ValueError("Invalid audio window")

    @property
    def duration_ms(self):
        return self.end_ms-self.start_ms


def plan_windows(total_ms,*,core_ms=300000,context_ms=2000):
    """Core intervals partition the source; context overlaps adjacent cores."""
    if (any(type(n) is not int for n in (total_ms,core_ms,context_ms))
            or not 1<=total_ms<=MAX_TOTAL_MS or not 1000<=core_ms<=MAX_WINDOW_MS
            or not 0<=context_ms<=min(10000,core_ms//2)
            or core_ms+2*context_ms>MAX_WINDOW_MS
            or (total_ms+core_ms-1)//core_ms>MAX_WINDOWS):
        raise ValueError("Invalid segmented audio plan")
    return tuple(AudioWindow(index,max(0,start-context_ms),min(total_ms,start+core_ms+context_ms),
                             start,min(total_ms,start+core_ms))
                 for index,start in enumerate(range(0,total_ms,core_ms)))


def _seconds(ms):
    return f"{ms//1000}.{ms%1000:03d}"


@contextmanager
def extract_window(ffmpeg,snapshot,window):
    """Extract one fixed-duration window from an already verified snapshot.

    Exact sample coverage is required; no synthetic padding of truncated audio.
    Container seek/timeline accuracy still needs native validation. The shared
    runner bounds captured stdout during execution, not total child memory.
    """
    with _extract_window(ffmpeg,snapshot,window,observe=False) as (audio,_):
        yield audio


@contextmanager
def _extract_window(ffmpeg,snapshot,window,*,observe):
    """Common extraction path; hash only the exact captured PCM when requested."""
    if not isinstance(window,AudioWindow):
        raise ValueError("Expected validated audio window")
    expected=window.duration_ms*32
    args=[_tool(ffmpeg),"-hide_banner","-v","error","-nostdin",
          "-ss",_seconds(window.start_ms),*_input(snapshot),
          "-map","0:a:0","-vn","-sn","-dn","-t",_seconds(window.duration_ms),
          "-ac","1","-ar","16000","-c:a","pcm_s16le","-f","s16le","pipe:1"]
    pcm=_run(args,180,expected)
    if len(pcm)!=expected:
        raise ValueError("Incomplete or oversized audio window")
    observed=pcm_identity(pcm,window.duration_ms) if observe else None
    with tempfile.TemporaryDirectory(prefix="cliplard-window-") as directory:
        audio=Path(directory)/"audio.wav"
        with wave.open(str(audio),"wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(16000)
            output.writeframes(pcm)
        yield audio,observed


def transcribe_window(ffmpeg,snapshot,window,provider):
    """Run one trusted local provider on a bounded prepared window.

    This is deliberately not exposed as a direct CLI or desktop command.
    Future orchestration must own the resource slot and permission checks.
    """
    identity=_provider_identity(provider)
    with extract_window(ffmpeg,snapshot,window) as audio:
        return _transcribe_prepared(audio,window,provider,identity)


def _provider_identity(provider):
    identity=(provider.name,provider.model,provider.simulated)
    if (any(not isinstance(v,str) or not v.strip() or len(v)>200 for v in identity[:2])
            or type(identity[2]) is not bool):
        raise ValueError("Invalid provider provenance")
    return identity


def _transcribe_prepared(audio,window,provider,identity):
    result=provider.transcribe(audio)
    if (not isinstance(result,Transcript) or result.audio_ms!=window.duration_ms
            or identity!=(provider.name,provider.model,provider.simulated)):
        raise ValueError("Window transcription coverage or provenance mismatch")
    return result


def _transcribe_window_observed(ffmpeg,snapshot,window,provider):
    """Return a result and raw PCM identity from the same extraction.

    No receipt on extraction/provider failure. This is an internal primitive,
    not a trusted worker, proof of model reads, or native seek attestation.
    """
    identity=_provider_identity(provider)
    with _extract_window(ffmpeg,snapshot,window,observe=True) as (audio,observed):
        result=_transcribe_prepared(audio,window,provider,identity)
    return result,observed


@dataclass(frozen=True)
class MergedAudio:
    language:str
    audio_ms:int
    segments:tuple[Segment,...]
    context_segments_discarded:int
    overlapping_segments_discarded:int


def _absolute(segment,offset):
    return Segment(segment.start_ms+offset,segment.end_ms+offset,segment.text,
                   tuple(Word(w.start_ms+offset,w.end_ms+offset,w.text) for w in segment.words))


def merge_windows(total_ms,windows,transcripts):
    """Merge complete window results without changing their word timestamps.

    Each whole segment is owned by the core containing its source midpoint.
    Context-only copies are discarded. If retained segments overlap across
    cores, keep the earliest by source start/end, then window index, and
    count the discarded conflict. No text-only global deduplication, invented
    words or timing, and no claim of lossless merging when models disagree.
    Results may exceed the legacy Transcript's 600-second limit.
    """
    if (type(total_ms) is not int or not 1<=total_ms<=MAX_TOTAL_MS
            or not isinstance(windows,tuple) or not isinstance(transcripts,tuple)
            or not 1<=len(windows)<=MAX_WINDOWS or len(windows)!=len(transcripts)):
        raise ValueError("Incomplete or invalid window collection")
    previous=0
    for index,window in enumerate(windows):
        if (not isinstance(window,AudioWindow) or window.index!=index
                or window.core_start_ms!=previous or window.end_ms>total_ms):
            raise ValueError("Noncontiguous window plan")
        previous=window.core_end_ms
    if previous!=total_ms:
        raise ValueError("Incomplete core coverage")
    language=None
    selected=[]
    context_dropped=overlap_dropped=word_count=text_bytes=segment_count=0
    for window,transcript in zip(windows,transcripts):
        if not isinstance(transcript,Transcript) or transcript.audio_ms!=window.duration_ms:
            raise ValueError("Missing or incompatible window result")
        if transcript.segments:
            if language is not None and transcript.language!=language:
                raise ValueError("Inconsistent window language")
            language=transcript.language
        for segment in transcript.segments:
            segment_count+=1
            word_count+=len(segment.words)
            text_bytes+=len(segment.text.encode("utf-8"))
            text_bytes+=sum(len(w.text.encode("utf-8")) for w in segment.words)
            if (segment_count>MAX_MERGED_SEGMENTS or word_count>MAX_MERGED_WORDS
                    or text_bytes>MAX_TEXT_BYTES):
                raise ValueError("Merged transcript exceeds bounds")
            # Doubled midpoint avoids rounding a boundary into the wrong core.
            midpoint2=segment.start_ms+segment.end_ms+2*window.start_ms
            if not 2*window.core_start_ms<=midpoint2<2*window.core_end_ms:
                context_dropped+=1
                continue
            selected.append((_absolute(segment,window.start_ms),window.index))
    selected.sort(key=lambda item:(item[0].start_ms,item[0].end_ms,item[1]))
    merged=[]
    for segment,_ in selected:
        if merged and segment.start_ms<merged[-1].end_ms:
            overlap_dropped+=1
            continue
        merged.append(segment)
    return MergedAudio(language or transcripts[0].language,total_ms,tuple(merged),
                       context_dropped,overlap_dropped)
