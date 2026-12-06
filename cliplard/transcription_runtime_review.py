"""Bounded executable byte review and package metadata, not runtime attestation."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import sys

from . import __version__
from .local_models import PACKAGES
from .media_tools import _tool
from .setup_diagnostics import _package

MAX_EXECUTABLE_BYTES=512*1024**2


def _signature(info):
    return info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns


def _same_opened_file(before,opened,*,windows):
    # Windows path and descriptor stat can expose different file-ID and
    # creation/change-time representations (notably for running executables).
    # Compare common size/mtime across APIs; retain full within-API comparisons
    # before/after hashing. This is not protection from a hostile path swap.
    if windows:
        return (before.st_size,before.st_mtime_ns)==(opened.st_size,opened.st_mtime_ns)
    return _signature(before)==_signature(opened)


def _fingerprint(path):
    path=Path(path)
    if not path.is_absolute():
        raise ValueError("Expected absolute trusted executable")
    target=path.resolve(strict=True)
    before=target.lstat()
    if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=MAX_EXECUTABLE_BYTES:
        raise ValueError("Unsupported executable file")
    flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)
    with os.fdopen(os.open(target,flags),"rb") as stream:
        initial=os.fstat(stream.fileno())
        if not stat.S_ISREG(initial.st_mode) or not _same_opened_file(before,initial,windows=sys.platform=="win32"):
            raise ValueError("Executable changed")
        remaining=before.st_size
        digest=hashlib.sha256()
        while remaining:
            chunk=stream.read(min(1024**2,remaining))
            if not chunk:
                raise ValueError("Executable changed")
            digest.update(chunk)
            remaining-=len(chunk)
        if stream.read(1) or _signature(os.fstat(stream.fileno()))!=_signature(initial):
            raise ValueError("Executable changed")
    if path.resolve(strict=True)!=target or _signature(target.lstat())!=_signature(before):
        raise ValueError("Executable changed")
    return {"sha256":digest.hexdigest(),"size_bytes":before.st_size}


def review(ffmpeg,ffprobe,*,confirmed=False,expected_sha256=None):
    if confirmed is not True or (expected_sha256 is not None and (
            not isinstance(expected_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",expected_sha256))):
        raise ValueError("Explicit runtime byte review required")
    _tool(ffmpeg)
    _tool(ffprobe)
    evidence={"application_version":__version__,"python_version":".".join(map(str,sys.version_info[:3])),
              "platform":sys.platform,"machine":platform.machine(),
              "executables":{"python":_fingerprint(sys.executable),"ffmpeg":_fingerprint(ffmpeg),
                             "ffprobe":_fingerprint(ffprobe)},
              "package_metadata":{name:_package(name) for name in PACKAGES}}
    digest=hashlib.sha256(json.dumps(evidence,sort_keys=True,separators=(",",":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()
    if expected_sha256 is not None and digest!=expected_sha256:
        raise ValueError("Runtime review changed")
    return {"schema_version":1,**evidence,"review_sha256":digest,
            "expected_review_matched":expected_sha256 is not None,
            "package_metadata_complete":all(p["state"]=="detected" and p["version"] is not None
                                            for p in evidence["package_metadata"].values()),
            "executable_bytes_checked":True,"package_code_verified":False,
            "shared_libraries_verified":False,"runtime_verified":False,
            "subprocesses_launched":False,"inference_performed":False,
            "cache_authorized":False,"launch_authorized":False,"publishing_enabled":False}
