"""Strict desktop request parsing and lexical local path policy.

This is not a filesystem sandbox: mounts, symlinks, reparse points and
concurrent path replacement need separate native controls.
"""
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import unicodedata

MAX_DEPTH=32
MAX_NODES=8192
_RESERVED=re.compile(r"(?i)(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$)")


def _pairs(items):
    result={}
    for key,value in items:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key]=value
    return result


def _constant(value):
    raise ValueError("Non-finite JSON value")


def parse_request(raw,limit):
    if not isinstance(raw,str):
        raise ValueError("Invalid desktop request")
    try:
        if len(raw.encode("utf-8"))>limit:
            raise ValueError("Oversized desktop request")
        data=json.loads(raw,object_pairs_hook=_pairs,parse_constant=_constant)
        stack=[(data,0)]
        nodes=0
        while stack:
            item,depth=stack.pop()
            nodes+=1
            if nodes>MAX_NODES or depth>MAX_DEPTH:
                raise ValueError("Desktop request complexity exceeded")
            if isinstance(item,str):
                item.encode("utf-8")
            elif isinstance(item,float) and not math.isfinite(item):
                raise ValueError("Non-finite JSON number")
            elif isinstance(item,dict):
                stack.extend((k,depth+1) for k in item)
                stack.extend((v,depth+1) for v in item.values())
            elif isinstance(item,list):
                stack.extend((v,depth+1) for v in item)
        return data
    except (ValueError,RecursionError,UnicodeError) as exc:
        raise ValueError("Invalid desktop JSON request") from exc


def safe_text(value,limit):
    return (isinstance(value,str) and len(value)<=limit and
            not any(unicodedata.category(c) in ("Cc","Cf","Cs") for c in value))


def lexical_path(value,*,windows):
    if (not safe_text(value,4096) or not value or
            value.startswith(("//","\\"))):
        raise ValueError("Expected absolute local path")
    path=(PureWindowsPath if windows else PurePosixPath)(value)
    if not path.is_absolute() or not path.name or ".." in path.parts:
        raise ValueError("Invalid absolute local path")
    if windows:
        if not re.fullmatch(r"[A-Za-z]:",path.drive):
            raise ValueError("Expected local drive path")
        for part in path.parts[1:]:
            if (part.endswith((" ",".")) or any(c in '<>:"|?*' for c in part)
                    or _RESERVED.fullmatch(part.split(".",1)[0].rstrip(" "))):
                raise ValueError("Unsupported Windows path component")
    elif "\\" in value:
        raise ValueError("Ambiguous local path separator")
    return path


def local_path(value):
    lexical_path(value,windows=os.name=="nt")
    return Path(value)


def read_bounded_json(stream,limit):
    """Read one bounded UTF-8 request; callers still validate exact fields."""
    # Individual commands retain their own limits; subtitles require 32 KiB.
    if type(limit) is not int or not 1<=limit<=32768:
        raise ValueError("Invalid desktop request limit")
    raw=stream.read(limit+1)
    if not isinstance(raw,bytes) or len(raw)>limit:
        raise ValueError("Oversized or invalid desktop request")
    try:
        return raw.decode("utf-8")
    except UnicodeError as exc:
        raise ValueError("Invalid desktop request encoding") from exc
