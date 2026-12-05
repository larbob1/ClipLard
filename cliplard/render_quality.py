"""Explicit, read-only diagnostics for eligible finalized local exports."""
from contextlib import contextmanager
import hashlib
import math
import os
from pathlib import Path
import stat
import tempfile
import time

from .audio_analysis import analyze_pcm,RATE
from .clip_library import _row,verify_clip,caption_link
from .clip_candidates import _row as candidate_row
from .media_tools import _input,_tool,_run
from .media_slots import media_slot
from .processing_input import require_disk_space
from .renderer import validate_output,MAX_OUTPUT_BYTES

FRAME_BYTES=64*64
SAMPLE_FPS=2
MAX_FRAMES=242
BLACK_THRESHOLD=20
BLACK_FRACTION=.98


def summarize_frames(raw,*,expected_seconds):
    if (type(expected_seconds) not in (int,float) or not math.isfinite(expected_seconds)
            or not 1<=expected_seconds<=120 or not isinstance(raw,bytes)
            or not raw or len(raw)%FRAME_BYTES or len(raw)>MAX_FRAMES*FRAME_BYTES):
        raise ValueError("Invalid sampled frame coverage")
    count=len(raw)//FRAME_BYTES
    if abs(count-expected_seconds*SAMPLE_FPS)>2:
        raise ValueError("Incomplete sampled frame coverage")
    black=[]
    for i in range(count):
        frame=raw[i*FRAME_BYTES:(i+1)*FRAME_BYTES]
        if sum(pixel<=BLACK_THRESHOLD for pixel in frame)>=math.ceil(FRAME_BYTES*BLACK_FRACTION):
            black.append(i)
    return {"sampled_frames":count,"sample_rate_fps":SAMPLE_FPS,
            "black_sample_indices":black,"black_sample_fraction":round(len(black)/count,4),
            "continuous_detection":False}


@contextmanager
def _snapshot(row):
    path=Path(row["path"])
    size=row["size_bytes"]
    if type(size) is not int or not 0<size<MAX_OUTPUT_BYTES or path.is_symlink():
        raise ValueError("Invalid export snapshot")
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size!=size:
        raise ValueError("Export changed")
    with tempfile.TemporaryDirectory(prefix="cliplard-qc-") as tmp:
        require_disk_space(tmp,size)
        target=Path(tmp)/"export.mp4"
        digest=hashlib.sha256()
        flags=os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)|getattr(os,"O_BINARY",0)
        with os.fdopen(os.open(path,flags),"rb") as source,target.open("xb") as output:
            opened=os.fstat(source.fileno())
            if not os.path.samestat(before,opened) or not stat.S_ISREG(opened.st_mode):
                raise ValueError("Export changed")
            remaining=size
            while remaining:
                chunk=source.read(min(remaining,1024*1024))
                if not chunk:
                    raise ValueError("Export changed")
                remaining-=len(chunk)
                digest.update(chunk)
                output.write(chunk)
            if source.read(1):
                raise ValueError("Export changed")
            after=os.fstat(source.fileno())
        current=path.lstat()
        if (not os.path.samestat(after,current) or path.is_symlink()
                or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns)
                or (after.st_size,after.st_mtime_ns)!=(current.st_size,current.st_mtime_ns)
                or digest.hexdigest()!=row["output_sha256"]):
            raise ValueError("Export changed")
        yield target


def duplicates(conn,campaign_id,clip_id):
    row=_row(conn,campaign_id,clip_id)
    matches=conn.execute("""SELECT r.id FROM rendered_clips r
        JOIN clip_candidates c ON c.id=r.candidate_id JOIN transcripts t ON t.id=c.transcript_id
        WHERE t.campaign_id=? AND r.state='exported' AND r.id!=?
        AND r.output_sha256=? AND r.size_bytes=? ORDER BY r.created_at,r.id LIMIT 51""",
        (campaign_id,clip_id,row["output_sha256"],row["size_bytes"])).fetchall()
    return {"matching_record_ids":[r[0] for r in matches[:50]],"truncated":len(matches)>50,
            "kind":"recorded_exact_bytes","other_files_verified":False}


def inspect_export(conn,campaign_id,clip_id,sample,ffmpeg,ffprobe,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Quality inspection requires idle connection")
    row=_row(conn,campaign_id,clip_id)
    linked=caption_link(conn,row)
    if row["state"]!="exported" or not verify_clip(conn,campaign_id,clip_id,clock=clock)["local_processing_eligible"]:
        raise ValueError("Export is not eligible for quality inspection")
    candidate=candidate_row(conn,campaign_id,row["candidate_id"])
    expected=(candidate["end_ms"]-candidate["start_ms"])/1000
    if not 1<=expected<=120:
        raise ValueError("Invalid export coverage")
    warnings=[]
    video=audio=metadata=None
    decode="not_checked"
    with media_slot(conn,"inspect",sample,clock=clock):
        with _snapshot(row) as snapshot:
            try:
                info=validate_output(ffprobe,snapshot,expected,profile=row["profile"])
                if (info.width,info.height)!=(row["width"],row["height"]) or abs(info.duration_seconds-row["duration_seconds"])>.01:
                    raise ValueError("Recorded metadata differs")
                metadata=info.to_dict()
            except (ValueError,OSError):
                warnings.append("metadata_validation_failed")
            if metadata is not None:
                try:
                    _run([_tool(ffmpeg),"-v","error","-nostdin","-xerror",*_input(snapshot),
                          "-map","0:V:0","-map","0:a:0","-f","null","-"],180,8192)
                    decode="passed"
                except (ValueError,OSError):
                    decode="failed"
                    warnings.append("decode_failed")
                if decode=="passed":
                    try:
                        raw=_run([_tool(ffmpeg),"-v","error","-nostdin","-xerror",*_input(snapshot),
                                  "-map","0:V:0","-an","-sn","-dn","-vf","fps=2,scale=64:64,format=gray",
                                  "-threads","1","-f","rawvideo","-pix_fmt","gray","pipe:1"],
                                 120,MAX_FRAMES*FRAME_BYTES)
                        video=summarize_frames(raw,expected_seconds=expected)
                        if video["black_sample_indices"]:
                            warnings.append("black_samples")
                    except (ValueError,OSError):
                        warnings.append("video_sampling_failed")
                    try:
                        pcm=_run([_tool(ffmpeg),"-v","error","-nostdin","-xerror",*_input(snapshot),
                                  "-map","0:a:0","-vn","-sn","-dn","-ac","2","-ar",str(RATE),
                                  "-c:a","pcm_s16le","-f","s16le","pipe:1"],120,
                                 int(expected*RATE*4)+1280)
                        audio=analyze_pcm(pcm,duration_ms=round(expected*1000))
                        if audio["full_scale_samples"]:
                            warnings.append("full_scale_samples")
                        if audio["sample_peak_dbfs"] is None:
                            warnings.append("silent_audio")
                    except (ValueError,OSError):
                        warnings.append("audio_analysis_failed")
            if (_row(conn,campaign_id,clip_id)!=row or caption_link(conn,row)!=linked
                    or candidate_row(conn,campaign_id,row["candidate_id"])!=candidate
                    or not verify_clip(conn,campaign_id,clip_id,clock=clock)["local_processing_eligible"]):
                raise ValueError("Export eligibility or provenance changed")
            matches=duplicates(conn,campaign_id,clip_id)
    if matches["matching_record_ids"]:
        warnings.append("recorded_duplicate")
    return {"clip_id":clip_id,"output_sha256":row["output_sha256"],"metadata":metadata,
            "decode":decode,"video":video,"audio":audio,"duplicates":matches,"warnings":warnings,
            "status":"review_required" if warnings else "no_sampled_warnings",
            "publishing_enabled":False}
