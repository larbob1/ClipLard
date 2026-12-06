"""Versioned offline compatibility planning. No live platform requirements."""
from dataclasses import dataclass,asdict
import json
import math
from pathlib import Path
import time

from . import publication_drafts as drafts,clip_library,mock_accounts
from .clip_candidates import _row as candidate_row,_check_candidate
from .caption_editor import approved_cues
from .captions import build_cues
from .branding import read_logo
from .crop_plans import _hex

MAX_INPUT=4096
ASPECTS=("9:16","16:9","1:1","4:5")
_RATIOS={s:tuple(map(int,s.split(":"))) for s in ASPECTS}

@dataclass(frozen=True)
class Preset:
    schema_version:int
    platform:str
    aspect:str
    min_duration_ms:int
    max_duration_ms:int
    max_title_chars:int
    max_description_chars:int
    max_caption_chars:int
    cover_required:bool

    def __post_init__(self):
        if (type(self.schema_version) is not int or self.schema_version!=1 or
                not isinstance(self.platform,str) or self.platform not in drafts.LIMITS or
                not isinstance(self.aspect,str) or self.aspect not in ASPECTS or
                type(self.cover_required) is not bool):
            raise ValueError("Invalid preset identity")
        title,description=drafts.LIMITS[self.platform]
        for v,lo,hi in ((self.min_duration_ms,1000,120000),(self.max_duration_ms,1000,120000),
                        (self.max_title_chars,1,title),(self.max_description_chars,0,description),
                        (self.max_caption_chars,1,500)):
            if type(v) is not int or not lo<=v<=hi:
                raise ValueError("Invalid preset limit")
        if self.min_duration_ms>self.max_duration_ms:
            raise ValueError("Invalid duration interval")


def default(platform):
    if not isinstance(platform,str) or platform not in drafts.LIMITS:
        raise ValueError("Unknown fixture platform")
    title,desc=drafts.LIMITS[platform]
    return Preset(1,platform,"9:16",1000,60000,title,desc,84,False)


def parse(platform,payload=None):
    if payload is None:
        return default(platform)
    if not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid preset input")
    try:
        config=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid preset JSON") from exc
    if not isinstance(config,dict) or set(config)!=set(asdict(default(platform))) or config["platform"]!=platform:
        raise ValueError("Invalid preset fields or platform")
    return Preset(**config)


def inventory():
    return {"schema_version":1,"presets":[asdict(default(p)) for p in drafts.LIMITS],
            "fixture_limits_only":True,"publishing_enabled":False}


def report(conn,cid,did,*,preset_json=None,cover_path=None,cover_confirmed=False,expected_draft_sha256=None,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Compatibility report requires idle connection")
    drafts._id(cid)
    drafts._id(did)
    if expected_draft_sha256 is not None and not _hex(expected_draft_sha256):
        raise ValueError("Invalid expected draft digest")
    with conn:
        conn.execute("BEGIN")
        stored=conn.execute("SELECT * FROM publication_drafts WHERE campaign_id=? AND id=?",(cid,did)).fetchone()
        if stored is None or (expected_draft_sha256 is not None and stored[5]!=expected_draft_sha256):
            raise ValueError("Unknown or changed draft")
        account=mock_accounts.detail(conn,stored[3],clock=clock)
        draft=drafts._decode(stored,account)
        preset=parse(account["platform"],preset_json)
        config=asdict(preset)
        digest=drafts._digest(drafts._json(config))
        if drafts._provenance(conn,cid,stored[2],clock)!=stored[6]:
            raise ValueError("Draft provenance changed")
        row=clip_library._row(conn,cid,stored[2])
        width,height=row["width"],row["height"]
        seconds=row["duration_seconds"]
        if (type(width) is not int or type(height) is not int or not 1<=width<=16384 or not 1<=height<=16384
                or type(seconds) not in (int,float) or not math.isfinite(seconds) or not 1<=seconds<=120.25):
            raise ValueError("Invalid recorded export geometry")
        duration=int(round(seconds*1000))
        a,b=_RATIOS[preset.aspect]
        metadata=draft["metadata"]
        reasons=[]
        if width*b!=height*a:
            reasons.append("aspect_mismatch")
        if not preset.min_duration_ms<=duration<=preset.max_duration_ms:
            reasons.append("duration_outside_preset")
        if len(metadata["title"])>preset.max_title_chars:
            reasons.append("title_too_long")
        if len(metadata["description"])>preset.max_description_chars:
            reasons.append("description_too_long")
        linked=clip_library.caption_link(conn,row)
        candidate=candidate_row(conn,cid,row["candidate_id"])
        if linked:
            cues,_=approved_cues(conn,cid,candidate["id"],linked[1],linked[2],historical=True,clock=clock)
            caption_basis="approved_export_revision"
        else:
            # These are proposed sidecar cues, not a measurement of burned-in text.
            transcript=_check_candidate(conn,cid,candidate,clock=clock).transcript
            start=candidate["start_ms"]
            end=min(candidate["end_ms"],start+duration)
            cues=build_cues(transcript,start,end,mode="words")
            caption_basis="proposed_transcript_cues"
        longest=max((len(c.text) for c in cues),default=0)
        if longest>preset.max_caption_chars:
            reasons.append("caption_too_long")
        cover=None
        if cover_path is not None:
            if cover_confirmed is not True:
                raise ValueError("Explicit local cover inspection required")
            info,_=read_logo(Path(cover_path).expanduser())
            cover={k:info[k] for k in ("sha256","width","height")}
        if preset.cover_required and cover is None:
            reasons.append("cover_required")
        return {"schema_version":1,"draft_id":did,"preset":config,"preset_sha256":digest,
                "recorded_video":{"width":width,"height":height,"duration_ms":duration},
                "caption_basis":caption_basis,"caption_count":len(cues),"max_caption_chars":longest,
                "title_chars":len(metadata["title"]),"description_chars":len(metadata["description"]),
                "cover":cover,"compatible_with_fixture":not reasons,"reasons":reasons,
                "fixture_limits_only":True,"native_media_probe":False,
                "publication_permission_verified":False,"publishing_enabled":False}
