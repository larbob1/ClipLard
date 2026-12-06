"""Versioned local branding templates and deterministic preview compilation.

No production render dispatch, external font lookup or logo upload.
Local references are not a sandbox against hostile same-user processes.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import time
from types import MappingProxyType
from uuid import uuid4
import zlib

from .campaigns import get_campaign
from .caption_styles import encode_ass
from .crop_plans import _payload,_digest,_hex

FONTS=MappingProxyType({"sans":"DejaVu Sans","serif":"DejaVu Serif","mono":"DejaVu Sans Mono"})
STYLES=("outline","box","word-highlight","word-pop")
MAX_LOGO=2*1024*1024
MAX_PAYLOAD=8192


def _png_info(payload):
    # Narrow static RGB/RGBA PNG subset. Reject animation, metadata and
    # unsupported encodings instead of delegating untrusted parsing.
    if not isinstance(payload,bytes) or not 45<=len(payload)<=MAX_LOGO or payload[:8]!=b"\x89PNG\r\n\x1a\n":
        raise ValueError("Expected bounded PNG")
    offset=8
    dimensions=None
    compressed=[]
    ended=False
    while offset<len(payload):
        if offset+12>len(payload):
            raise ValueError("Truncated PNG")
        size=struct.unpack_from(">I",payload,offset)[0]
        kind=payload[offset+4:offset+8]
        end=offset+12+size
        if end>len(payload):
            raise ValueError("Truncated PNG chunk")
        data=payload[offset+8:end-4]
        if zlib.crc32(kind+data)&0xffffffff!=struct.unpack_from(">I",payload,end-4)[0]:
            raise ValueError("PNG CRC mismatch")
        if kind==b"IHDR" and offset==8 and size==13:
            w,h,depth,color,comp,filt,interlace=struct.unpack(">IIBBBBB",data)
            if not (1<=w<=1024 and 1<=h<=1024 and depth==8 and color in (2,6)
                    and (comp,filt,interlace)==(0,0,0)):
                raise ValueError("Unsupported PNG geometry or format")
            dimensions=(w,h,3 if color==2 else 4)
        elif kind==b"IDAT" and dimensions is not None and len(compressed)<1024:
            compressed.append(data)
        elif kind==b"IEND" and size==0 and compressed and end==len(payload):
            ended=True
            break
        else:
            raise ValueError("Unsupported PNG chunk")
        offset=end
    if not ended:
        raise ValueError("Incomplete PNG")
    w,h,channels=dimensions
    stride=w*channels+1
    limit=stride*h
    try:
        decoder=zlib.decompressobj()
        raw=decoder.decompress(b"".join(compressed),limit+1)
        if len(raw)!=limit or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise ValueError("Invalid PNG pixel payload")
    except zlib.error as exc:
        raise ValueError("Invalid PNG compression") from exc
    if any(raw[i]>4 for i in range(0,limit,stride)):
        raise ValueError("Invalid PNG scanline filter")
    return w,h


def read_logo(path):
    path=Path(path)
    if (not path.is_absolute() or path.suffix.lower()!=".png" or path.is_symlink()
            or path.resolve(strict=True)!=path):
        raise ValueError("Canonical absolute PNG path required")
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or not 1<=before.st_size<=MAX_LOGO:
        raise ValueError("Invalid logo asset")
    flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)
    with os.fdopen(os.open(path,flags),"rb") as stream:
        opened=os.fstat(stream.fileno())
        if not os.path.samestat(before,opened) or not stat.S_ISREG(opened.st_mode):
            raise ValueError("Logo changed")
        payload=stream.read(MAX_LOGO+1)
        after=os.fstat(stream.fileno())
    current=path.lstat()
    if (not os.path.samestat(after,current) or path.is_symlink()
            or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns)
            or (after.st_size,after.st_mtime_ns)!=(current.st_size,current.st_mtime_ns)
            or len(payload)!=before.st_size):
        raise ValueError("Logo changed")
    width,height=_png_info(payload)
    return {"path":str(path),"sha256":hashlib.sha256(payload).hexdigest(),
            "width":width,"height":height},payload


def _color(value):
    if not isinstance(value,str) or not re.fullmatch(r"#[0-9A-F]{6}",value):
        raise ValueError("Expected uppercase RGB hex color")
    return value


def _template(config):
    if (not isinstance(config,dict) or set(config)!={"schema_version","name","font","color","caption_style","logo"}
            or type(config["schema_version"]) is not int or config["schema_version"]!=1
            or not isinstance(config["name"],str) or not re.fullmatch(r"[A-Za-z0-9 _-]{1,64}",config["name"])
            or not config["name"].strip()
            or not isinstance(config["font"],str) or config["font"] not in FONTS
            or config["caption_style"] not in STYLES):
        raise ValueError("Invalid branding template")
    _color(config["color"])
    logo=config["logo"]
    if logo is not None:
        if (not isinstance(logo,dict) or set(logo)!={"path","sha256","width","height"}
                or not isinstance(logo["path"],str) or not _hex(logo["sha256"])
                or any(type(logo[k]) is not int or not 1<=logo[k]<=1024 for k in ("width","height"))):
            raise ValueError("Invalid logo reference")
        if read_logo(logo["path"])[0]!=logo:
            raise ValueError("Logo fingerprint changed")
    return config


def _head(conn,campaign_id,template_id):
    return conn.execute("""SELECT revision,payload_json,payload_sha256,created_at
        FROM branding_templates WHERE campaign_id=? AND template_id=? ORDER BY revision DESC LIMIT 1""",
        (campaign_id,template_id)).fetchone()


def _decode(row):
    if row is None:
        raise ValueError("Unknown branding template")
    revision,raw,digest,created=row
    if not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_PAYLOAD or _digest(raw)!=digest:
        raise ValueError("Branding integrity failed")
    return _template(json.loads(raw))


def save(conn,campaign_id,*,name,font,color,caption_style,logo_path=None,
         logo_confirmed=False,template_id=None,expected_revision=0,clock=time.time):
    if (conn.in_transaction or type(expected_revision) is not int or not 0<=expected_revision<10000
            or type(logo_confirmed) is not bool or (logo_path is not None and logo_confirmed is not True)):
        raise ValueError("Invalid template save or missing logo-use confirmation")
    if template_id is None:
        if expected_revision!=0:
            raise ValueError("New template requires revision zero")
        template_id=uuid4().hex
    elif not isinstance(template_id,str) or not re.fullmatch(r"[0-9a-f]{32}",template_id) or expected_revision==0:
        raise ValueError("Invalid template revision")
    logo=read_logo(logo_path)[0] if logo_path is not None else None
    config=_template({"schema_version":1,"name":name,"font":font,"color":color,
                      "caption_style":caption_style,"logo":logo})
    raw=_payload(config)
    if len(raw.encode("utf-8"))>MAX_PAYLOAD:
        raise ValueError("Oversized template")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        return _save_locked(conn,campaign_id,template_id,expected_revision,config,clock=clock)


def _save_locked(conn,campaign_id,template_id,expected_revision,config,*,clock):
    """Shared append body; callers own an explicit write transaction."""
    if (not conn.in_transaction or type(expected_revision) is not int
            or not 0<=expected_revision<10000 or not isinstance(template_id,str)
            or not re.fullmatch(r"[0-9a-f]{32}",template_id)):
        raise ValueError("Invalid locked template save")
    get_campaign(conn,campaign_id)
    head=_head(conn,campaign_id,template_id)
    if (head[0] if head else 0)!=expected_revision:
        raise ValueError("Template changed; refresh")
    # Check previous bytes, but allow legacy callers to replace a missing logo.
    if head and _digest(head[1])!=head[2]:
        raise ValueError("Branding integrity failed")
    raw=_payload(_template(config))
    if len(raw.encode("utf-8"))>MAX_PAYLOAD:
        raise ValueError("Oversized template")
    now=int(clock())
    if now<0 or (head and now<head[3]):
        raise ValueError("Invalid template time")
    digest=_digest(raw)
    conn.execute("INSERT INTO branding_templates VALUES (?,?,?,?,?,?)",
                 (campaign_id,template_id,expected_revision+1,raw,digest,now))
    return {"template_id":template_id,"revision":expected_revision+1,"sha256":digest}


def load(conn,campaign_id,template_id,revision,digest):
    get_campaign(conn,campaign_id)
    if type(revision) is not int or not _hex(digest):
        raise ValueError("Invalid branding reference")
    head=_head(conn,campaign_id,template_id)
    if head is None or (head[0],head[2])!=(revision,digest):
        raise ValueError("Current branding revision required")
    return _decode(head)


def compile_preview(conn,campaign_id,template_id,revision,digest,cues,*,duration_ms):
    """Return private preview assets, no arbitrary ASS tags or filtergraph."""
    config=load(conn,campaign_id,template_id,revision,digest)
    base=encode_ass(cues,duration_ms=duration_ms,style=config["caption_style"])
    lines=base.decode("utf-8").splitlines(keepends=True)
    for i,line in enumerate(lines):
        if line.startswith("Style: Default,"):
            fields=line.rstrip("\n").split(",")
            fields[1]=FONTS[config["font"]]
            rgb=config["color"][1:]
            fields[3]=fields[4]="&H00"+rgb[4:6]+rgb[2:4]+rgb[0:2]
            lines[i]=",".join(fields)+"\n"
            break
    else:
        raise ValueError("Missing trusted style")
    logo_bytes=None
    overlay=None
    if config["logo"] is not None:
        ref,logo_bytes=read_logo(config["logo"]["path"])
        if ref!=config["logo"]:
            raise ValueError("Logo fingerprint changed")
        w,h=ref["width"],ref["height"]
        scale=min(1,144/w,144/h)
        overlay={"x":96,"y":160,"width":max(1,int(w*scale)),"height":max(1,int(h*scale))}
    return {"ass": "".join(lines).encode("utf-8"),"logo_png":logo_bytes,
            "logo_geometry":overlay,"simulated":True,"publishing_enabled":False}
