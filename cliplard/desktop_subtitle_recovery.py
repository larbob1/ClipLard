"""Bounded read-only managed subtitle file observation, not export attribution.

The configured application data root is trusted. No caller-supplied paths,
database access, current eligibility checks, file creation or automatic retry.
Best-effort pathname/handle checks do not constitute a native filesystem sandbox.
"""
import hashlib
import json
import os
from pathlib import Path
import stat
import time

from .captions import MAX_BYTES
from .crop_plans import _hex
from .desktop_subtitle_export import DIRECTORY,filename,_directory_identity,_check_directory
from .desktop_subtitle_sidecar import _request as selection_request
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=2048
_FIELDS={"selection","plan_sha256","payload_sha256","size_bytes","cue_count","prepared_at"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid subtitle recovery reference")
    selection=selection_request(json.dumps(r["selection"]))
    if (not _hex(r["plan_sha256"]) or not _hex(r["payload_sha256"])
            or type(r["size_bytes"]) is not int or not 1<=r["size_bytes"]<=MAX_BYTES
            or type(r["cue_count"]) is not int or not 1<=r["cue_count"]<=2000
            or _epoch(r["prepared_at"])<selection["approved_at"]):
        raise ValueError("Invalid subtitle recovery reference")
    return r


def _file_info(path):
    info=path.lstat()
    if (not stat.S_ISREG(info.st_mode) or path.is_symlink()
            or getattr(info,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0)
            or not info.st_ino or info.st_nlink!=1 or path.resolve(strict=True)!=path
            or not 0<=info.st_size<=MAX_BYTES):
        raise ValueError("Unsupported managed subtitle file")
    return info


def _identity(info):
    return info.st_dev,info.st_ino


def _signature(info):
    return (*_identity(info),info.st_mode,info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def _read_once(path,*,windows):
    before=_file_info(path)
    fd=os.open(path,os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as stream:
        opened=os.fstat(stream.fileno())
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink!=1
                or not 0<=opened.st_size<=MAX_BYTES or _identity(opened)!=_identity(before)
                or not windows and _signature(opened)!=_signature(before)):
            raise ValueError("Managed subtitle file changed")
        payload=stream.read(MAX_BYTES+1)
        if len(payload)!=opened.st_size or len(payload)>MAX_BYTES or _signature(opened)!=_signature(os.fstat(stream.fileno())):
            raise ValueError("Managed subtitle file changed")
        current=_file_info(path)
        if _identity(current)!=_identity(opened) or not windows and _signature(current)!=_signature(opened):
            raise ValueError("Managed subtitle file changed")
    return payload,_identity(opened)


def _observe(data_dir,name):
    root=Path(data_dir).expanduser().absolute()
    root_id=_directory_identity(root)
    directory=root/DIRECTORY
    try:
        directory.lstat()
    except FileNotFoundError:
        if _directory_identity(root)!=root_id:
            raise ValueError("Managed subtitle root changed")
        return None
    directory_id=_directory_identity(directory)
    if directory_id[0]!=root_id[0]:
        raise ValueError("Unsupported managed subtitle directory")
    path=directory/name
    try:
        path.lstat()
    except FileNotFoundError:
        _check_directory(root,root_id,directory,directory_id)
        return None
    windows=os.name=="nt"
    payload,identity=_read_once(path,windows=windows)
    if windows:
        again,other=_read_once(path,windows=True)
        if payload!=again or identity!=other:
            raise ValueError("Managed subtitle file changed")
    _check_directory(root,root_id,directory,directory_id)
    if _identity(_file_info(path))!=identity:
        raise ValueError("Managed subtitle file changed")
    return {"size_bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest()}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    now=_epoch(int(clock()))
    if now<r["prepared_at"]:
        raise ValueError("Subtitle recovery clock regressed")
    name=filename(r["selection"],r["plan_sha256"])
    observed=_observe(data_dir,name)
    status=("absent" if observed is None else "matching"
            if observed=={"size_bytes":r["size_bytes"],"sha256":r["payload_sha256"]} else "conflicting")
    return {"schema_version":1,"reference":r,"observed_at":now,
            "destination":{"kind":"managed_subtitle_exports","directory":DIRECTORY,"filename":name},
            "file":observed,"status":status,"read_only":True,"file_bytes_checked":observed is not None,
            "file_contents_disclosed":False,"absolute_path_disclosed":False,
            "database_checked":False,"source_and_export_checked":False,"approval_checked":False,
            "write_attempt_verified":False,"absence_proves_failure":False,"sidecar_written":False,
            "revision_written":False,"publishing_enabled":False}
