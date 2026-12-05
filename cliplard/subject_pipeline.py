"""Verified candidate crop preview with bounded grayscale frame sampling."""
from dataclasses import asdict
import hashlib
import math
from pathlib import Path
import time

from .clip_candidates import load_approved_candidate
from .crop_planner import Observation,plan_crop
from .media_tools import _input,_tool,_run,probe_snapshot
from .processing_input import verified_input,_permission

METHOD="cascade-crop-preview-v1"


def sample_dimensions(width,height):
    if any(type(v) is not int or not 32<=v<=16384 for v in (width,height)):
        raise ValueError("Unsupported frame dimensions")
    scale=min(1,480/max(width,height))
    w,h=int(width*scale)//2*2,int(height*scale)//2*2
    if min(w,h)<32:
        raise ValueError("Source aspect ratio too extreme for detector")
    return w,h


def sample_frame(ffmpeg,snapshot,at_ms,width,height,*,timeout=15):
    if type(at_ms) is not int or at_ms<0 or any(
            type(v) is not int or not 32<=v<=480 for v in (width,height)):
        raise ValueError("Invalid frame sampling request")
    # Seek to requested source time. Actual decoded PTS is not reported.
    payload=_run([_tool(ffmpeg),"-hide_banner","-v","error","-nostdin",
        "-noautorotate","-ss",f"{at_ms/1000:.3f}",*_input(snapshot),
        "-map","0:V:0","-an","-sn","-dn","-frames:v","1",
        "-vf",f"scale={width}:{height},format=gray","-threads","1",
        "-c:v","rawvideo","-pix_fmt","gray","-f","rawvideo","pipe:1"],timeout,width*height)
    if len(payload)!=width*height:
        raise ValueError("Frame unavailable or incomplete")
    return payload


def preview_crop(conn,campaign_id,candidate_id,ffmpeg,ffprobe,detector,*,interval_ms=2000,
                 clock=time.time,monotonic=time.monotonic):
    if type(interval_ms) is not int or not 2000<=interval_ms<=10000:
        raise ValueError("Frame interval must be 2000 to 10000 ms")
    row=load_approved_candidate(conn,campaign_id,candidate_id,clock=clock)
    path=Path(conn.execute("SELECT path FROM transcripts WHERE id=? AND campaign_id=?",
                          (row["transcript_id"],campaign_id)).fetchone()[0])
    permission=_permission(conn,campaign_id,path)
    if permission is None or permission[0]!=row["source_sha256"]:
        raise ValueError("Permission changed")
    if getattr(detector,"simulated",True) is not False or getattr(detector,"name",None)!="opencv-cascade-v1":
        raise ValueError("Expected local detector")
    deadline=monotonic()+180
    with verified_input(conn,campaign_id,path,clock=clock) as snapshot:
        with snapshot.open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=row["source_sha256"]:
                raise ValueError("Snapshot provenance changed")
        info=probe_snapshot(ffprobe,snapshot)
        if row["end_ms"]>math.floor(info.duration_seconds*1000):
            raise ValueError("Candidate exceeds video duration")
        w,h=sample_dimensions(info.width,info.height)
        observations=[]
        for offset in range(0,row["end_ms"]-row["start_ms"],interval_ms):
            remaining=deadline-monotonic()
            if remaining<1:
                raise ValueError("Frame sampling deadline exceeded")
            if _permission(conn,campaign_id,path)!=permission:
                raise ValueError("Permission changed during sampling")
            pixels=sample_frame(ffmpeg,snapshot,row["start_ms"]+offset,w,h,timeout=min(15,remaining))
            observations.append(Observation(offset,detector.detect(pixels,w,h)))
        if monotonic()>deadline:
            raise ValueError("Frame sampling deadline exceeded")
        digest=detector.model_sha256
        if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Missing detector provenance")
        points=plan_crop(info.width,info.height,tuple(observations))
        if (_permission(conn,campaign_id,path)!=permission or
                load_approved_candidate(conn,campaign_id,candidate_id,clock=clock)!=row):
            raise ValueError("Candidate or permission changed")
    # No raw frames, face boxes or identity information returned.
    return {"candidate_id":candidate_id,"source_sha256":row["source_sha256"],
            "transcript_sha256":row["transcript_sha256"],"reviewed_at":row["reviewed_at"],
            "method":METHOD,"model_sha256":digest,"interval_ms":interval_ms,
            "source_width":info.width,"source_height":info.height,
            "duration_ms":row["end_ms"]-row["start_ms"],"sample_count":len(observations),
            "samples_with_subject":sum(bool(o.boxes) for o in observations),
            "points":[asdict(p) for p in points],"publishing_enabled":False}
