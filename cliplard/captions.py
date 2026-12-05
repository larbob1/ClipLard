"""Local clip-relative caption cues and explicit no-overwrite SRT export."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import tempfile
import time
import unicodedata

from .transcription import Transcript
from .clip_candidates import _row as candidate_row, _check_candidate
from .clip_library import _row as clip_row, _integrity, verify_clip

METHOD = "srt-v1"
MAX_BYTES = 1024 * 1024


@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int
    text: str

    def __post_init__(self):
        if type(self.start_ms) is not int or type(self.end_ms) is not int or not 0 <= self.start_ms < self.end_ms:
            raise ValueError("Invalid cue timing")
        if not isinstance(self.text,str) or not self.text.strip() or len(self.text)>20000:
            raise ValueError("Invalid cue text")
        if any(unicodedata.category(c) in ("Cc","Cs") for c in self.text):
            raise ValueError("Unexpected control character")


def _clean(text):
    # Plain SRT text only: neutralize common subtitle markup delimiters.
    text="".join(" " if c.isspace() or unicodedata.category(c) in ("Cc","Cs") else c for c in text)
    return " ".join(text.split()).translate(str.maketrans("<>{}","＜＞｛｝"))


def build_cues(transcript,start_ms,end_ms,*,mode="segments"):
    """Use actual segment or word times; never invent timings.

    Partial segments without complete word timestamps are omitted rather
    than exposing text outside the selected interval. Word mode groups up
    to six complete words, 84 characters and three seconds when possible.
    A single long word keeps its own timing. No semantic caption editing.
    """
    if not isinstance(transcript,Transcript) or any(type(x) is not int for x in (start_ms,end_ms)):
        raise ValueError("Invalid caption input")
    if not 0<=start_ms<end_ms<=transcript.audio_ms or end_ms-start_ms>120000:
        raise ValueError("Invalid caption coverage")
    if mode not in ("segments","words"):
        raise ValueError("Unknown caption mode")
    cues=[]
    def add(a,b,text):
        text=_clean(text)
        if text:
            cues.append(Cue(a-start_ms,b-start_ms,text))
    for segment in transcript.segments:
        if segment.end_ms<=start_ms or segment.start_ms>=end_ms:
            continue
        if mode=="segments" and start_ms<=segment.start_ms and segment.end_ms<=end_ms:
            add(segment.start_ms,segment.end_ms,segment.text)
            continue
        if not segment.words:
            # Segment fallback for a complete segment; never invent word timing.
            if start_ms<=segment.start_ms and segment.end_ms<=end_ms:
                add(segment.start_ms,segment.end_ms,segment.text)
            continue
        group=[]
        for word in segment.words:
            if word.start_ms<start_ms or word.end_ms>end_ms or not _clean(word.text):
                continue
            proposed=" ".join(w.text for w in (*group,word))
            if group and (len(group)>=6 or len(_clean(proposed))>84 or
                          word.end_ms-group[0].start_ms>3000 or word.start_ms-group[-1].end_ms>1000):
                add(group[0].start_ms,group[-1].end_ms," ".join(w.text for w in group))
                group=[]
            group.append(word)
        if group:
            add(group[0].start_ms,group[-1].end_ms," ".join(w.text for w in group))
    return tuple(cues)


def build_emphasis_cues(transcript,start_ms,end_ms):
    """Display individual actual words, or a whole complete untimed segment.

    No estimated per-word times are introduced for untimed transcript text.
    """
    if (not isinstance(transcript,Transcript) or any(type(x) is not int for x in (start_ms,end_ms))
            or not 0<=start_ms<end_ms<=transcript.audio_ms or end_ms-start_ms>120000):
        raise ValueError("Invalid caption coverage")
    cues=[]
    for segment in transcript.segments:
        for item in segment.words or (segment,):
            if start_ms<=item.start_ms<item.end_ms<=end_ms:
                text=_clean(item.text)
                if text:
                    cues.append(Cue(item.start_ms-start_ms,item.end_ms-start_ms,text))
                    if len(cues)>10000:
                        raise ValueError("Too many emphasis cues")
    return tuple(cues)


def _stamp(ms):
    hours,ms=divmod(ms,3600000)
    minutes,ms=divmod(ms,60000)
    seconds,ms=divmod(ms,1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


def encode_srt(cues,*,duration_ms):
    if type(duration_ms) is not int or not 1<=duration_ms<=120000:
        raise ValueError("Invalid subtitle duration")
    if not isinstance(cues,tuple) or len(cues)>10000:
        raise ValueError("Invalid cue collection")
    blocks=[]
    previous=0
    for i,cue in enumerate(cues,1):
        if not isinstance(cue,Cue) or cue.start_ms<previous or cue.end_ms>duration_ms:
            raise ValueError("Overlapping or out-of-range caption")
        text=_clean(cue.text)
        if not text:
            raise ValueError("Empty caption")
        blocks.append(f"{i}\n{_stamp(cue.start_ms)} --> {_stamp(cue.end_ms)}\n{text}\n\n")
        previous=cue.end_ms
    payload="".join(blocks).encode("utf-8")
    if not payload or len(payload)>MAX_BYTES:
        raise ValueError("Empty or oversized subtitle output")
    return payload


def export_srt(conn,campaign_id,clip_id,destination,*,mode="segments",clock=time.time):
    """Export captions for an intact, eligible rendered clip. No publishing.

    Returns source/clip provenance and subtitle digest. Sidecar history is not
    stored yet. Uses a private temporary directory and exclusive hard link.
    """
    if conn.in_transaction:
        raise ValueError("Caption export requires idle connection")
    destination=Path(destination).expanduser()
    if not destination.is_absolute() or destination.suffix.lower()!=".srt":
        raise ValueError("Expected absolute SRT output path")
    destination=destination.parent.resolve(strict=True)/destination.name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Subtitle already exists")
    clip=clip_row(conn,campaign_id,clip_id)
    checked=verify_clip(conn,campaign_id,clip_id,clock=clock)
    if not checked["local_processing_eligible"]:
        raise ValueError("Clip unavailable or not eligible")
    candidate=candidate_row(conn,campaign_id,clip["candidate_id"])
    stored=_check_candidate(conn,campaign_id,candidate,clock=clock)
    if candidate["state"]!="approved" or any(candidate[key]!=clip[key] for key in
            ("source_sha256","transcript_sha256","reviewed_at")):
        raise ValueError("Clip review or provenance changed")
    start=candidate["start_ms"]
    duration=min(candidate["end_ms"]-start,int(clip["duration_seconds"]*1000))
    from .clip_library import caption_link,check_caption_link
    linked=caption_link(conn,clip)
    if linked is not None:
        from .caption_editor import approved_cues
        check_caption_link(conn,campaign_id,clip,historical=True,clock=clock)
        cues,_=approved_cues(conn,campaign_id,candidate["id"],linked[1],linked[2],historical=True,clock=clock)
    else:
        cues=build_cues(stored.transcript,start,start+duration,mode=mode)
    payload=encode_srt(cues,duration_ms=duration)
    digest=hashlib.sha256(payload).hexdigest()
    with tempfile.TemporaryDirectory(prefix=".cliplard-captions-",dir=destination.parent) as tmp:
        stage=Path(tmp)/"captions.srt"
        stage.write_bytes(payload)
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if (clip_row(conn,campaign_id,clip_id)!=clip or
                candidate_row(conn,campaign_id,clip["candidate_id"])!=candidate or
                _integrity(clip)!="verified" or
                _check_candidate(conn,campaign_id,candidate,clock=clock)!=stored):
                raise ValueError("Clip or permission changed during caption export")
            if caption_link(conn,clip)!=linked:
                raise ValueError("Caption link changed")
            check_caption_link(conn,campaign_id,clip,historical=True,clock=clock)
            os.link(stage,destination)
    return {"clip_id":clip_id,"candidate_id":candidate["id"],
            "transcript_sha256":clip["transcript_sha256"],"clip_sha256":clip["output_sha256"],
            "sha256":digest,"method":METHOD,"mode":mode,"cue_count":len(cues),
            "duration_ms":duration,"size_bytes":len(payload),"publishing_enabled":False}
