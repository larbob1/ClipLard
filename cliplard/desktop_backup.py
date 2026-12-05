"""Bounded read-only desktop backup preview request, never an execution bridge."""
import json
import os
from pathlib import Path
import unicodedata

from .backup_preview import backup_preview, restore_preview

MAX_INPUT=16384


def _path(value):
    if (not isinstance(value,str) or not 1<=len(value)<=4096
            or any(unicodedata.category(c) in ("Cc","Cf","Cs") for c in value)
            or value.startswith(("//","\\"))
            or not Path(value).is_absolute()):
        raise ValueError("Expected an absolute local path")
    path=Path(value)
    if ".." in path.parts or path.name in ("",".",".."):
        raise ValueError("Invalid local path")
    if os.name=="nt":
        if len(path.drive)!=2 or path.drive[1]!=":" or any(":" in part for part in path.parts[1:]):
            raise ValueError("Expected local drive path")
    return path


def request(data_dir,raw):
    if not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid backup preview request")
    data=json.loads(raw)
    if not isinstance(data,dict) or set(data)!={"mode","destination","source","trusted_source"}:
        raise ValueError("Invalid backup preview fields")
    if type(data["trusted_source"]) is not bool:
        raise ValueError("Invalid trust confirmation")
    dest=_path(data["destination"])
    if data["mode"]=="backup" and data["source"] is None and not data["trusted_source"]:
        result=backup_preview(data_dir,dest)
    elif data["mode"]=="restore" and data["trusted_source"] is True:
        result=restore_preview(_path(data["source"]),dest)
    else:
        raise ValueError("Restore preview requires explicitly trusted source")
    # Do not expose the advisory execution token through a read-only bridge.
    return {k:v for k,v in result.items() if k!="preview_sha256"}
