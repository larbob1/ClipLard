"""Offline prerequisite inventory. No tool execution, installation or DB access."""
from importlib import metadata
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import sys

from . import __version__
from .migrations import SCHEMA_VERSION

TOOLS=("node","npm","rustc","cargo","ffmpeg","ffprobe","nvidia-smi","pkg-config")
PACKAGES=("cliplard","setuptools","faster-whisper","ctranslate2","av","opencv-python","opencv-python-headless")
VERSION=re.compile(r"[A-Za-z0-9][A-Za-z0-9.+!_-]{0,79}")


def _tool(name):
    try:
        return "detected" if shutil.which(name) is not None else "not_detected"
    except (OSError,ValueError):
        return "unknown"


def _package(name):
    try:
        version=metadata.version(name)
    except metadata.PackageNotFoundError:
        return {"state":"not_detected","version":None}
    except (OSError,ValueError,UnicodeError):
        return {"state":"unknown","version":None}
    return {"state":"detected","version":version if isinstance(version,str) and VERSION.fullmatch(version) else None}


def _interpreter_configuration():
    value=os.environ.get("CLIPLARD_PYTHON")
    if not value:
        return "not_configured"
    try:
        path=Path(value)
        if not path.is_absolute():
            return "not_absolute"
        if sys.platform=="win32" and path.suffix.lower()!=".exe":
            return "not_windows_executable"
        return "file_detected" if path.is_file() else "file_not_detected"
    except (OSError,ValueError):
        return "unknown"


def _data_directory_configuration():
    """Advisory metadata-only check, never select or initialize app data."""
    value=os.environ.get("CLIPLARD_DESKTOP_DATA_DIR")
    if not value:
        return "not_configured"
    try:
        path=Path(value)
        if not path.is_absolute():
            return "not_absolute"
        info=path.lstat()
        if stat.S_ISLNK(info.st_mode) or path.is_junction():
            return "link_or_junction"
        if not stat.S_ISDIR(info.st_mode):
            return "not_directory"
        resolved=path.resolve(strict=True)
        if resolved.parent==resolved:
            return "filesystem_root"
        if not resolved.is_dir():
            return "not_directory"
        return "directory_detected"
    except FileNotFoundError:
        return "directory_not_detected"
    except (OSError,RuntimeError,ValueError):
        return "unknown"


def report():
    system="windows" if sys.platform=="win32" else "linux" if sys.platform.startswith("linux") else "other"
    python_ok=sys.version_info[:2]>=(3,12)
    tools={name:_tool(name) for name in TOOLS}
    packages={name:_package(name) for name in PACKAGES}
    configuration=_interpreter_configuration()
    directory_configuration=_data_directory_configuration()
    build_names=("node","npm","rustc","cargo")
    return {
        "schema_version":1,"application_version":__version__,
        "expected_database_schema":SCHEMA_VERSION,
        "platform":system,"target_platform":system in ("linux","windows"),
        "python_version":".".join(map(str,sys.version_info[:3])),
        "python_minimum_met":python_ok,"sqlite_version":sqlite3.sqlite_version,
        "isolated_python_mode":bool(sys.flags.isolated),
        "desktop_interpreter_configuration":configuration,
        "desktop_data_directory_configuration":directory_configuration,
        "desktop_launch_configuration_detected":configuration=="file_detected"
            and directory_configuration=="directory_detected",
        "desktop_data_directory_isolation_verified":False,
        "tools":tools,"package_metadata":packages,
        "desktop_build_tools_detected":all(tools[n]=="detected" for n in build_names),
        "media_tools_detected":all(tools[n]=="detected" for n in ("ffmpeg","ffprobe")),
        "transcription_packages_detected":all(packages[n]["state"]=="detected" for n in ("faster-whisper","ctranslate2","av")),
        "desktop_build_verified":False,"tool_versions_verified":False,
        "interpreter_identity_verified":False,"native_dependencies_verified":False,
        "model_assets_verified":False,"gpu_runtime_verified":False,
        "network_access_performed":False,"subprocesses_launched":False,
        "database_opened":False,"installation_performed":False,"publishing_enabled":False,
        "limitations":["path_lookup_not_executable_trust","package_metadata_not_import_or_runtime_test",
                       "node_rust_os_prerequisites_require_separate_review",
                       "configured_interpreter_not_executed",
                       "data_directory_metadata_not_isolation_or_writability_test",
                       "no_dependency_resolution_or_security_audit"],
    }
