"""Bounded read-only desktop backup preview request, never an execution bridge."""
import json
from .desktop_validation import parse_request, local_path

from .backup_preview import backup_preview, restore_preview

MAX_INPUT=16384


def _path(value):
    return local_path(value)

def request(data_dir,raw):
    data=parse_request(raw,MAX_INPUT)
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
