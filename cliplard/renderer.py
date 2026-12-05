"""Explicit local rendering of approved candidates; no publication or overwrite."""
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
import time
from uuid import uuid4

from .clip_candidates import load_approved_candidate, _row, _check_candidate
from .media_tools import _input, _tool, _run, parse_probe, probe_snapshot
from .processing_input import verified_input, _permission, require_disk_space
from .clip_library import record_prepared, mark_export, require_export_owner
from .render_profiles import SOURCE, DYNAMIC, get_profile, LOUDNORM_FILTER
from .crop_plans import read_plan, filtergraph
from .captions import build_cues
from .caption_styles import encode_ass
from .hardware import encoder_args, select_profile

MAX_OUTPUT_BYTES = 256 * 1024**2
DURATION_TOLERANCE = 0.25


def _hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def _render(ffmpeg,snapshot,output,start_ms,end_ms,*,profile=SOURCE):
    layout=get_profile(profile)
    if layout.dynamic:
        raise ValueError("Dynamic profile requires validated crop plan")
    if any(type(n) is not int for n in (start_ms,end_ms)) or not (
            0<=start_ms<end_ms and 1000<=end_ms-start_ms<=120000):
        raise ValueError("Invalid clip range")
    composite_args=["-filter_threads","1","-noautorotate"] if layout.composite else []
    seek=["-ss",f"{start_ms/1000:.3f}"]
    # Input seek for normalized profiles so the filter does not analyze
    # the discarded preceding interval. No tempo or silence-removal filter.
    input_args=[*seek,"-t",f"{(end_ms-start_ms)/1000:.3f}",*_input(snapshot)] if layout.audio_normalized else [*_input(snapshot),*seek]
    audio_args=["-af",LOUDNORM_FILTER] if layout.audio_normalized else []
    args=[_tool(ffmpeg),"-hide_banner","-v","error","-nostdin","-n",*composite_args,*input_args,
          "-t",f"{(end_ms-start_ms)/1000:.3f}",
          "-map","0:V:0","-map","0:a:0","-sn","-dn","-map_metadata","-1","-map_chapters","-1",
          "-vf",layout.filtergraph,*encoder_args(layout.encoder),*audio_args,"-c:a","aac","-b:a","128k","-ar","48000",
          "-ac","2","-movflags","+faststart","-fs",str(MAX_OUTPUT_BYTES),"-f","mp4",str(output)]
    _run(args,300,8192)


def _render_dynamic(ffmpeg,snapshot,output,row,plan,*,encoder="libx264"):
    # Input seek precedes the crop filter; filter time begins at first decoded
    # frame. Disable rotation to match coded-coordinate detector sampling.
    graph=filtergraph(plan,row)
    args=[_tool(ffmpeg),"-hide_banner","-v","error","-nostdin","-n",
          "-noautorotate","-ss",f"{row['start_ms']/1000:.3f}",*_input(snapshot),
          "-t",f"{(row['end_ms']-row['start_ms'])/1000:.3f}",
          "-map","0:V:0","-map","0:a:0","-sn","-dn","-map_metadata","-1","-map_chapters","-1",
          "-metadata:s:v:0","rotate=0","-vf",graph,*encoder_args(encoder),"-c:a","aac",
          "-b:a","128k","-ar","48000","-ac","2","-movflags","+faststart","-fs",
          str(MAX_OUTPUT_BYTES),"-f","mp4",str(output)]
    _run(args,300,8192)


def _burn_captions(ffmpeg,base,output,payload,*,encoder="libx264"):
    # Constant filename and private working directory avoid filtergraph path
    # escaping and prevent transcript text from becoming FFmpeg arguments.
    if base.parent!=output.parent:
        raise ValueError("Expected common staging directory")
    (base.parent/"captions.ass").write_bytes(payload)
    args=[_tool(ffmpeg),"-hide_banner","-v","error","-nostdin","-n",*_input(base),
          "-map","0:V:0","-map","0:a:0","-sn","-dn","-map_metadata","-1","-map_chapters","-1",
          "-vf","ass=filename=captions.ass",*encoder_args(encoder),"-c:a","copy",
          "-movflags","+faststart","-fs",str(MAX_OUTPUT_BYTES),"-f","mp4",str(output)]
    _run(args,300,8192,cwd=base.parent)


def _check_orientation(video):
    # Reject rather than guess display transforms. Explicit square pixels only.
    tags=video.get("tags",{})
    sides=video.get("side_data_list",[])
    if (video.get("sample_aspect_ratio")!="1:1" or not isinstance(tags,dict)
            or not isinstance(sides,list) or any(not isinstance(side,dict) for side in sides)
            or (type(tags.get("rotate","0")) not in (str,int))
            or tags.get("rotate","0") not in ("0",0)
            or any(str(side.get("side_data_type","")).casefold()=="display matrix" or "rotation" in side
                   for side in sides)):
        raise ValueError("Dynamic crop requires unrotated square-pixel video")


def validate_dynamic_source(ffprobe,snapshot,plan):
    payload=_run([_tool(ffprobe),"-v","error",*_input(snapshot),
        "-show_entries","stream=codec_type,width,height,sample_aspect_ratio:stream_disposition=attached_pic:stream_tags=rotate:stream_side_data=side_data_type,rotation",
        "-of","json"],30,1024**2)
    try:
        streams=json.loads(payload)["streams"]
        video=next(s for s in streams if s.get("codec_type")=="video" and
                   not s.get("disposition",{}).get("attached_pic",0))
        _check_orientation(video)
        if (video["width"],video["height"])!=(plan["source_width"],plan["source_height"]):
            raise ValueError("Source dimensions changed")
    except (KeyError,TypeError,StopIteration,AttributeError,ValueError) as exc:
        raise ValueError("Unsupported dynamic source geometry") from exc


def validate_stream_timing(streams,expected_seconds):
    """Container-level timeline checks, not proof of perceptual synchronization."""
    try:
        video=next(s for s in streams if s["codec_type"]=="video")
        audio=next(s for s in streams if s["codec_type"]=="audio")
        vs,vd,aas,ad=(float(s[k]) for s,k in ((video,"start_time"),(video,"duration"),
                                              (audio,"start_time"),(audio,"duration")))
        if not all(math.isfinite(v) for v in (vs,vd,aas,ad)) or not (
            vd>0 and ad>0 and abs(vs)<=.1 and abs(aas)<=.1 and abs(vs-aas)<=.1 and
            abs(vd-expected_seconds)<=.25 and abs(ad-expected_seconds)<=.25 and
            abs((vs+vd)-(aas+ad))<=.25):
            raise ValueError("Stream timing outside tolerance")
    except (KeyError,TypeError,StopIteration,ValueError,OverflowError) as exc:
        raise ValueError("Dynamic clip stream timing failed") from exc


def validate_output(ffprobe,output,expected_seconds,*,profile=SOURCE):
    layout=get_profile(profile)
    if output.is_symlink() or not output.is_file() or not 0<output.stat().st_size<MAX_OUTPUT_BYTES:
        raise ValueError("Invalid output file size")
    payload=_run([_tool(ffprobe),"-v","error",*_input(output),
        "-show_entries","format=duration:stream=codec_type,codec_name,width,height,pix_fmt,sample_aspect_ratio,avg_frame_rate,start_time,duration:stream_disposition=attached_pic:stream_tags=rotate:stream_side_data=side_data_type,rotation",
        "-of","json"],30,1024**2)
    info=parse_probe(payload)
    streams=json.loads(payload)["streams"]
    if (len(streams)!=2 or
        sum(s.get("codec_type")=="video" and s.get("codec_name")=="h264" and
            s.get("pix_fmt")=="yuv420p" and not s.get("disposition",{}).get("attached_pic",0)
            for s in streams)!=1 or
        sum(s.get("codec_type")=="audio" and s.get("codec_name")=="aac" for s in streams)!=1 or
        not info.has_audio or info.width%2 or info.height%2 or max(info.width,info.height)>1920 or
        abs(info.duration_seconds-expected_seconds)>DURATION_TOLERANCE):
        raise ValueError("Rendered clip failed metadata validation")
    if layout.dimensions is not None:
        video=next(s for s in streams if s["codec_type"]=="video")
        if (info.width,info.height)!=layout.dimensions or video.get("sample_aspect_ratio")!="1:1":
            raise ValueError("Rendered clip does not match vertical profile")
    if layout.dynamic or layout.composite:
        _check_orientation(video)
    if layout.dynamic or layout.composite or layout.audio_normalized:
        validate_stream_timing(streams,expected_seconds)
    return info


def render_candidate(conn,campaign_id,candidate_id,destination,ffmpeg,ffprobe,*,profile=SOURCE,allow_cpu_fallback=False,crop_plan_id=None,expected_candidate=None,expected_permission=None,expected_crop_digest=None,journal_callback=None,caption_revision=None,caption_revision_sha256=None,clock=time.time):
    """Render one reviewed candidate from verified bytes and export atomically.

    Uses a private staging directory on the destination filesystem and an
    exclusive hard-link operation. Filesystems without hard links fail closed.
    A durable prepared journal precedes export; ambiguous interruptions are
    retained for manual review rather than silently adopting output files.
    """
    layout=get_profile(profile)
    if conn.in_transaction:
        raise ValueError("Rendering requires idle connection")
    destination=Path(destination).expanduser()
    if destination.suffix.lower()!=".mp4" or not destination.is_absolute():
        raise ValueError("Expected absolute MP4 output path")
    destination=destination.parent.resolve(strict=True)/destination.name
    if destination.exists() or destination.is_symlink():
        raise ValueError("Output already exists")
    row=load_approved_candidate(conn,campaign_id,candidate_id,clock=clock)
    if expected_candidate is not None and row!=expected_candidate:
        raise ValueError("Queued candidate changed")
    if layout.dynamic!=(crop_plan_id is not None):
        raise ValueError("Dynamic profile requires a crop plan; other profiles do not accept one")
    if (caption_revision is None)!=(caption_revision_sha256 is None) or (
            caption_revision is not None and layout.caption_style is None):
        raise ValueError("Edited captions require a caption profile and exact revision")
    edited_payload=None
    if caption_revision is not None:
        from .caption_editor import approved_payload
        edited_payload=approved_payload(conn,campaign_id,candidate_id,caption_revision,
                                        caption_revision_sha256,style=layout.caption_style,clock=clock)
    crop_digest=plan=None
    if crop_plan_id is not None:
        crop_digest,plan=read_plan(conn,campaign_id,row,crop_plan_id)
        if expected_crop_digest is not None and crop_digest!=expected_crop_digest:
            raise ValueError("Queued crop plan changed")
    path=Path(conn.execute("SELECT path FROM transcripts WHERE id=? AND campaign_id=?",
                           (row["transcript_id"],campaign_id)).fetchone()[0])
    permission=_permission(conn,campaign_id,path)
    if expected_permission is not None and permission!=expected_permission:
        raise ValueError("Queued permission changed")
    if permission is None or permission[0]!=row["source_sha256"]:
        raise ValueError("Permission changed")
    _tool(ffmpeg)
    _tool(ffprobe)
    requested_profile=profile
    profile,fallback_used=select_profile(ffmpeg,profile,allow_cpu_fallback=allow_cpu_fallback)
    layout=get_profile(profile)
    with verified_input(conn,campaign_id,path,clock=clock) as snapshot:
        if _hash(snapshot)!=row["source_sha256"]:
            raise ValueError("Snapshot does not match reviewed source")
        source=probe_snapshot(ffprobe,snapshot)
        if not source.has_audio or row["end_ms"]/1000>source.duration_seconds:
            raise ValueError("Clip exceeds media coverage or lacks audio")
        if layout.composite:
            if not (32<=source.width<=16384 and 32<=source.height<=16384 and
                    source.width%4==0 and source.height%2==0):
                raise ValueError("Composite layout requires bounded aligned source geometry")
            validate_dynamic_source(ffprobe,snapshot,{"source_width":source.width,"source_height":source.height})
        if plan is not None:
            validate_dynamic_source(ffprobe,snapshot,plan)
        require_disk_space(destination.parent,MAX_OUTPUT_BYTES*(2 if layout.caption_style is not None else 1))
        with tempfile.TemporaryDirectory(prefix=".cliplard-render-",dir=destination.parent) as tmp:
            output=Path(tmp)/"clip.mp4"
            expected=(row["end_ms"]-row["start_ms"])/1000
            caption_digest=None
            def render_base(target):
                if plan is not None:
                    _render_dynamic(ffmpeg,snapshot,target,row,plan,encoder=layout.encoder)
                else:
                    _render(ffmpeg,snapshot,target,row["start_ms"],row["end_ms"],profile=profile)

            if layout.caption_style is None:
                render_base(output)
            else:
                base=Path(tmp)/"base.mp4"
                render_base(base)
                base_info=validate_output(ffprobe,base,expected,profile=profile)
                require_disk_space(destination.parent,MAX_OUTPUT_BYTES)
                stored=_check_candidate(conn,campaign_id,row,clock=clock)
                duration=min(row["end_ms"]-row["start_ms"],int(base_info.duration_seconds*1000))
                if edited_payload is not None:
                    from .caption_editor import approved_cues
                    cues,_=approved_cues(conn,campaign_id,candidate_id,caption_revision,
                                         caption_revision_sha256,clock=clock)
                    # Reject shortening that would silently discard approved cues.
                    payload=encode_ass(cues,duration_ms=duration,style=layout.caption_style)
                    if payload!=edited_payload:
                        raise ValueError("Approved caption payload changed")
                else:
                    from .caption_styles import EMPHASIS_STYLES
                    from .captions import build_emphasis_cues
                    if layout.caption_style in EMPHASIS_STYLES:
                        cues=build_emphasis_cues(stored.transcript,row["start_ms"],row["start_ms"]+duration)
                    else:
                        cues=build_cues(stored.transcript,row["start_ms"],row["start_ms"]+duration,mode="words")
                    payload=encode_ass(cues,duration_ms=duration,style=layout.caption_style)
                caption_digest=hashlib.sha256(payload).hexdigest()
                _burn_captions(ffmpeg,base,output,payload,encoder=layout.encoder)
            info=validate_output(ffprobe,output,expected,profile=profile)
            # Decode the selected streams to detect decoder errors beyond metadata.
            _run([_tool(ffmpeg),"-v","error","-nostdin","-xerror",*_input(output),
                  "-map","0:V:0","-map","0:a:0","-f","null","-"],180,8192)
            digest=_hash(output)
            size=output.stat().st_size
            # Serialize the final policy check with database writers. No source
            # or destination is overwritten; permission changes block export.
            def recheck():
                if (_row(conn,campaign_id,candidate_id)!=row or
                        _permission(conn,campaign_id,path)!=permission):
                    raise ValueError("Candidate or permission changed during render")
                _check_candidate(conn,campaign_id,row,clock=clock)
                if plan is not None and read_plan(conn,campaign_id,row,crop_plan_id)!=(crop_digest,plan):
                    raise ValueError("Crop plan changed during rendering")
                if edited_payload is not None and approved_payload(conn,campaign_id,candidate_id,
                        caption_revision,caption_revision_sha256,style=layout.caption_style,clock=clock)!=edited_payload:
                    raise ValueError("Caption revision changed during rendering")

            token=uuid4().hex
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                recheck()
                clip_id=record_prepared(conn,row,destination,digest,size,info,now=int(clock()),
                                        profile=profile,caption_sha256=caption_digest,token=token,crop_plan_sha256=crop_digest)
                if edited_payload is not None:
                    conn.execute("INSERT INTO export_caption_revisions VALUES (?,?,?,?)",
                                 (clip_id,candidate_id,caption_revision,caption_revision_sha256))
                if journal_callback is not None:
                    journal_callback(conn,clip_id)
            # A crash between journal commit and final commit leaves a prepared
            # record. Never retry or adopt that path automatically.
            link_attempted=False
            linked=False
            try:
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    recheck()
                    require_export_owner(conn,clip_id,token,now=int(clock()))
                    link_attempted=True
                    os.link(output,destination)
                    linked=True
                    mark_export(conn,clip_id,"exported",token=token)
            except Exception as exc:
                # A policy failure before link, or an explicit EEXIST collision,
                # is known not to have exported our file. Other link/commit
                # failures stay prepared for manual reconciliation.
                if not link_attempted or (not linked and isinstance(exc,FileExistsError)):
                    with conn:
                        # Recovery may already have fenced this worker.
                        owned=conn.execute("SELECT state,export_token FROM rendered_clips WHERE id=?",
                                           (clip_id,)).fetchone()
                        if owned==("prepared",token):
                            mark_export(conn,clip_id,"failed",token=token)
                raise
            return {"clip_id":clip_id,"candidate_id":candidate_id,"size_bytes":size,"sha256":digest,
                    "media":info.to_dict(),"profile":profile,"requested_profile":requested_profile,
                    "encoder":layout.encoder,"cpu_fallback_used":fallback_used,
                    "caption_sha256":caption_digest,"crop_plan_sha256":crop_digest,"publishing_enabled":False}
