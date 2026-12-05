"""Explicit local model registration; no imports of inference engines or downloads.

Fingerprints cover a flat model directory's regular files, not package authenticity
or a hostile same-user filesystem. Production callers must verify assets again and
handle dependency/runtime identity before using a configuration as a cache key.
"""
from dataclasses import asdict
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import stat
import time
from uuid import uuid4

from .campaigns import get_campaign
from .whisper_adapter import WhisperConfig,_REQUIRED

MAX_FILES=64
MAX_BYTES=16*1024**3
OPTIONS=("device","compute_type","cpu_threads","language","beam_size")
PACKAGES=("faster-whisper","ctranslate2","av")


def _json(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)


def _digest(value):
    return hashlib.sha256(_json(value).encode("ascii")).hexdigest()


def _signature(s):
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)


def _directory(path):
    path=Path(path)
    if (not path.is_absolute() or path==path.parent or path.is_symlink() or path.is_junction()
            or not path.is_dir() or path.resolve(strict=True)!=path):
        raise ValueError("Use a canonical absolute dedicated model directory")
    return path


def _entries(directory):
    result={}
    total=0
    with os.scandir(directory) as entries:
        for entry in entries:
            if len(result)>=MAX_FILES or not re.fullmatch(r"[A-Za-z0-9_.-]{1,150}",entry.name):
                raise ValueError("Unsupported model directory contents")
            path=Path(entry.path)
            # Windows DirEntry.stat can leave inode/device fields zero.
            # Use direct lstat for comparison with the open descriptor.
            info=path.lstat()
            if (entry.is_symlink() or path.is_junction() or not stat.S_ISREG(info.st_mode)
                    or info.st_size<1):
                raise ValueError("Model assets must be nonempty regular files")
            total+=info.st_size
            if total>MAX_BYTES:
                raise ValueError("Model assets exceed byte limit")
            result[entry.name]=_signature(info)
    if not set(_REQUIRED)<=set(result):
        raise ValueError("Incomplete local model assets")
    return result


def fingerprint_assets(path):
    directory=_directory(path)
    entries=_entries(directory)
    manifest=[]
    for name,signature in sorted(entries.items()):
        file=directory/name
        flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)
        fd=os.open(file,flags)
        with os.fdopen(fd,"rb") as stream:
            initial=os.fstat(stream.fileno())
            if not stat.S_ISREG(initial.st_mode) or _signature(initial)!=signature:
                raise ValueError("Model asset changed")
            digest=hashlib.sha256()
            size=0
            while chunk:=stream.read(1024**2):
                size+=len(chunk)
                if size>signature[2]:
                    raise ValueError("Model asset grew")
                digest.update(chunk)
            if size!=signature[2] or _signature(os.fstat(stream.fileno()))!=signature:
                raise ValueError("Model asset changed")
        manifest.append({"name":name,"size_bytes":size,"sha256":digest.hexdigest()})
    if _directory(directory)!=directory or _entries(directory)!=entries:
        raise ValueError("Model directory changed during hashing")
    return manifest,_digest(manifest)


def _row(conn,model_id):
    if not isinstance(model_id,str) or not re.fullmatch(r"[0-9a-f]{32}",model_id):
        raise ValueError("Invalid model ID")
    row=conn.execute("SELECT id,label,directory,assets_sha256,manifest_json,registered_at FROM local_models WHERE id=?",(model_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown model")
    return row


def _manifest(row):
    raw=row[4]
    if not isinstance(raw,str) or len(raw)>65536:
        raise ValueError("Invalid stored model manifest")
    value=json.loads(raw)
    if not isinstance(value,list) or not 1<=len(value)<=MAX_FILES or _digest(value)!=row[3]:
        raise ValueError("Invalid stored model manifest")
    names=set()
    total=0
    for file in value:
        if (not isinstance(file,dict) or set(file)!={"name","size_bytes","sha256"}
                or not isinstance(file["name"],str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,150}",file["name"])
                or file["name"] in names or type(file["size_bytes"]) is not int or file["size_bytes"]<=0
                or not isinstance(file["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",file["sha256"])):
            raise ValueError("Invalid stored asset")
        names.add(file["name"])
        total+=file["size_bytes"]
    if not set(_REQUIRED)<=names or total>MAX_BYTES:
        raise ValueError("Invalid stored manifest bounds")
    return value


def register_model(conn,directory,label,*,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True or not isinstance(label,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",label):
        raise ValueError("Explicit trusted model registration required")
    directory=_directory(directory)
    manifest,digest=fingerprint_assets(directory)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        existing=conn.execute("SELECT 1 FROM local_models WHERE label=? OR directory=?",(label,str(directory))).fetchone()
        if existing:
            raise ValueError("Model label or directory already registered")
        identifier=uuid4().hex
        conn.execute("INSERT INTO local_models VALUES (?,?,?,?,?,?)",
                     (identifier,label,str(directory),digest,_json(manifest),int(clock())))
    return {"id":identifier,"label":label,"assets_sha256":digest,"publishing_enabled":False}


def verify_model(conn,model_id):
    if conn.in_transaction:
        raise ValueError("Verification requires idle connection")
    row=_row(conn,model_id)
    _manifest(row)
    try:
        _,digest=fingerprint_assets(row[2])
    except (OSError,ValueError,RuntimeError):
        return {"id":model_id,"state":"unavailable","publishing_enabled":False}
    return {"id":model_id,"state":"matches" if digest==row[3] else "changed",
            "publishing_enabled":False}


def inventory(conn,*,page=0):
    if conn.in_transaction or type(page) is not int or not 0<=page<=40000:
        raise ValueError("Invalid model page")
    with conn:
        conn.execute("BEGIN")
        total=conn.execute("SELECT COUNT(*) FROM local_models").fetchone()[0]
        page=min(page,max(0,(total-1)//25))
        rows=conn.execute("SELECT * FROM local_models ORDER BY label,id LIMIT 25 OFFSET ?",(page*25,)).fetchall()
        items=[{"id":r[0],"label":r[1],"assets_sha256":r[3],"file_count":len(_manifest(r)),
                "size_bytes":sum(f["size_bytes"] for f in _manifest(r)),
                "registered_at":r[5],"asset_status":"not_checked"} for r in rows]
    deps=[]
    for name in PACKAGES:
        try:
            version=metadata.version(name)
            deps.append({"name":name,"installed":True,"version":version[:100]})
        except metadata.PackageNotFoundError:
            deps.append({"name":name,"installed":False,"version":None})
    return {"schema_version":1,"page":page,"page_size":25,"total":total,"items":items,
            "dependencies":deps,"runtime_verified":False,"publishing_enabled":False}


def _config(row,options):
    if not isinstance(options,dict) or set(options)!=set(OPTIONS):
        raise ValueError("Invalid model preferences")
    config=WhisperConfig(Path(row[2]),row[1],**options)
    identity={"provider":"faster-whisper","assets_sha256":row[3],"model_label":row[1],"options":options}
    return config,_digest(identity)


def set_preference(conn,campaign_id,model_id,options,*,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True:
        raise ValueError("Explicit model preference confirmation required")
    row=_row(conn,model_id)
    _manifest(row)
    _,digest=_config(row,options)
    if verify_model(conn,model_id)["state"]!="matches":
        raise ValueError("Model assets no longer match registration")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        get_campaign(conn,campaign_id)
        if _row(conn,model_id)!=row:
            raise ValueError("Model registration changed")
        conn.execute("""INSERT INTO campaign_model_preferences VALUES (?,?,?,?,?)
            ON CONFLICT(campaign_id) DO UPDATE SET model_id=excluded.model_id,config_json=excluded.config_json,
            config_sha256=excluded.config_sha256,updated_at=excluded.updated_at""",
            (campaign_id,model_id,_json(options),digest,int(clock())))
    return preference(conn,campaign_id)


def preference(conn,campaign_id):
    get_campaign(conn,campaign_id)
    row=conn.execute("""SELECT model_id,config_json,config_sha256,updated_at
        FROM campaign_model_preferences WHERE campaign_id=?""",(campaign_id,)).fetchone()
    if row is None:
        return {"campaign_id":campaign_id,"preference":None,"publishing_enabled":False}
    return {"campaign_id":campaign_id,"preference":{"model_id":row[0],"options":json.loads(row[1]),
            "config_sha256":row[2],"updated_at":row[3]},"publishing_enabled":False}


def verified_preference(conn,campaign_id):
    """Explicit fresh byte check; no model loading or inference."""
    if conn.in_transaction:
        raise ValueError("Verification requires idle connection")
    before=preference(conn,campaign_id)["preference"]
    if before is None:
        raise ValueError("No model preference")
    row=_row(conn,before["model_id"])
    config,digest=_config(row,before["options"])
    if (digest!=before["config_sha256"] or verify_model(conn,row[0])["state"]!="matches"
            or preference(conn,campaign_id)["preference"]!=before or _row(conn,row[0])!=row):
        raise ValueError("Model preference or assets changed")
    return config,digest

def memory_preview(conn,campaign_id,sample,*,ram_bytes,vram_bytes,max_gpu_temperature_c=None):
    """Bind an explicit planning estimate to the recorded model configuration.

    Validates stored identity only; does not hash assets, load a model or reserve work.
    """
    from .resources import ModelMemoryEstimate,admission
    from .settings import read_settings
    from .media_slots import running_count
    if conn.in_transaction:
        raise ValueError("Memory preview requires idle connection")
    with conn:
        conn.execute("BEGIN")
        selected=preference(conn,campaign_id)["preference"]
        if selected is None:
            raise ValueError("No model preference")
        row=_row(conn,selected["model_id"])
        _manifest(row)
        config,digest=_config(row,selected["options"])
        if digest!=selected["config_sha256"]:
            raise ValueError("Model preference changed")
        estimate=ModelMemoryEstimate(digest,config.device,ram_bytes,vram_bytes)
        result=admission(read_settings(conn),sample,running=running_count(conn,int(time.time())),
                         requires_gpu=config.device=="cuda",memory_estimate=estimate,
                         max_gpu_temperature_c=max_gpu_temperature_c)
        return {"model_id":row[0],"estimate":asdict(estimate),"admission":result,
                "estimate_source":"caller_supplied","assets_verified":False,
                "runtime_verified":False,"publishing_enabled":False}
