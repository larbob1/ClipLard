"""Confirmed managed subtitle sidecar export; no caller-supplied file path.

The configured application data root is trusted. Reject redirected managed
directories and use an exclusive hard link, with no replace fallback.
Native hostile-filesystem race resistance is not claimed by this adapter.
"""
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import time

from . import publication_inspection
from .desktop_subtitle_sidecar import _request as prepare_request,_prepare_locked
from .desktop_validation import parse_request
from .crop_plans import _hex
from .scheduler_config import _epoch

MAX_INPUT=2048
MAX_RESPONSE=4096
DIRECTORY="subtitle-exports"


def _request(raw):
    value=parse_request(raw,MAX_INPUT)
    if not isinstance(value,dict) or value.get("confirmed") is not True or not _hex(value.get("plan_sha256")):
        raise ValueError("Explicit exact subtitle export confirmation required")
    r=prepare_request(json.dumps({k:v for k,v in value.items() if k not in ("confirmed","plan_sha256")}))
    return r,value["plan_sha256"]


def filename(r,plan_sha256):
    return f'{r["campaign_id"]}-{r["clip_id"]}-{r["target_language"]}-r{r["revision"]}-{plan_sha256}.{r["format"]}'


def _directory_identity(path):
    info=path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or path.is_symlink()
            or getattr(info,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0)
            or path.resolve(strict=True)!=path):
        raise ValueError("Redirected or unsupported managed subtitle directory")
    return info.st_dev,info.st_ino


def _managed_directory(data_dir):
    root=Path(data_dir).expanduser().absolute()
    root_id=_directory_identity(root)
    dest=root/DIRECTORY
    try:
        dest.mkdir(mode=0o700)
    except FileExistsError:
        pass
    directory_id=_directory_identity(dest)
    if directory_id[0]!=root_id[0] or _directory_identity(root)!=root_id:
        raise ValueError("Managed subtitle directory changed")
    return root,root_id,dest,directory_id


def _check_directory(root,root_id,directory,directory_id):
    if _directory_identity(root)!=root_id or _directory_identity(directory)!=directory_id:
        raise ValueError("Managed subtitle directory changed")


def report(data_dir,raw,*,clock=time.time):
    r,digest=_request(raw)
    now=_epoch(int(clock()))
    # The writable connection provides a database write lock, not a revision
    # mutation. The file and DB are not one atomic transaction.
    with publication_inspection.confirmed_write_database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            prepared,payload=_prepare_locked(conn,r,now)
            plan=prepared["plan"]
            if plan["plan_sha256"]!=digest:
                raise ValueError("Subtitle preparation changed; prepare again")
            name=filename(r,digest)
            result={"schema_version":1,"selection":r,"plan_sha256":digest,
                    "payload_sha256":plan["payload_sha256"],"size_bytes":plan["size_bytes"],
                    "cue_count":plan["cue_count"],"observed_at":now,
                    "destination":{"kind":"managed_subtitle_exports","directory":DIRECTORY,"filename":name},
                    "sidecar_written":True,"non_overwriting":True,"source_and_export_checked":True,
                    "approval_checked":True,"revision_written":False,"approval_written":False,
                    "translation_accuracy_verified":False,"platform_contacted":False,
                    "publication_permission_verified":False,"published":False,"publishing_enabled":False}
            if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
                raise ValueError("Subtitle export receipt too large")
            if hashlib.sha256(payload).hexdigest()!=plan["payload_sha256"] or len(payload)!=plan["size_bytes"]:
                raise ValueError("Subtitle payload changed")
            root,root_id,directory,directory_id=_managed_directory(data_dir)
            path=directory/name
            # lstat detects even dangling symlinks; the link remains exclusive
            # if another process creates the target after this precheck.
            try:
                path.lstat()
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError("Managed subtitle already exists")
            # Stage privately in the trusted data root, never in an arbitrary
            # caller destination. A filesystem without hard links must refuse.
            with tempfile.TemporaryDirectory(prefix=".cliplard-sidecar-",dir=root) as tmp:
                stage=Path(tmp)/"subtitle"
                with stage.open("xb") as out:
                    out.write(payload)
                    out.flush()
                    os.fsync(out.fileno())
                again,again_payload=_prepare_locked(conn,r,_epoch(int(clock())))
                if again["plan"]!=plan or again_payload!=payload:
                    raise ValueError("Subtitle provenance changed during export")
                _check_directory(root,root_id,directory,directory_id)
                os.link(stage,path)
            return result
