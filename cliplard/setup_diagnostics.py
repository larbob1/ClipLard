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


def _prerequisite_groups(system,python_ok,tools,packages,interpreter,directory):
    """Fixed advisory groups; no executable invocation or installation advice
    inferred from untrusted paths or package metadata.
    """
    def observed(state,positive):
        return "detected" if state==positive else "unknown" if state=="unknown" else "not_detected"

    def check(name,state,guidance):
        return {"check":name,"state":state,"guidance":None if state=="detected" else guidance}

    def tool_check(name):
        return check(name,tools[name],"Check the local installation and PATH for "+name+"; rerun setup diagnostics.")

    def package_check(name):
        return check(name,packages[name]["state"],
            "Review "+name+" in the intended local Python environment; no package was imported or installed.")

    def group(name,checks,remaining):
        states={row["state"] for row in checks}
        status="attention_required" if "not_detected" in states else "unknown" if "unknown" in states else "detected"
        return {"group":name,"status":status,"checks":checks,
                "runtime_verified":False,"remaining_validation":remaining}

    interpreter_guidance={
        "not_configured":"Set CLIPLARD_PYTHON to the absolute path of the intended installed backend interpreter.",
        "not_absolute":"Use an absolute interpreter path in CLIPLARD_PYTHON.",
        "not_windows_executable":"Select the intended Windows Python .exe file in CLIPLARD_PYTHON.",
        "file_not_detected":"Check that CLIPLARD_PYTHON points to an existing interpreter file.",
        "unknown":"Review the configured interpreter path and local file access.",
    }
    directory_guidance={
        "not_configured":"Select an existing trusted development data directory and set CLIPLARD_DESKTOP_DATA_DIR.",
        "not_absolute":"Use an absolute directory path in CLIPLARD_DESKTOP_DATA_DIR.",
        "link_or_junction":"Select a directory that is not itself a symbolic link or junction.",
        "not_directory":"Select an existing directory, not a file.",
        "filesystem_root":"Select a dedicated directory below the filesystem root.",
        "directory_not_detected":"Check that the intended data directory exists; use separate fixture data for development.",
        "unknown":"Review the configured directory and local file access.",
    }
    platform=check("target_platform","detected" if system in ("linux","windows") else "not_detected",
                   "Desktop development targets Linux and Windows.")
    python=check("current_python_minimum","detected" if python_ok else "not_detected",
                 "Use Python 3.12 or newer for this CLI environment.")
    cli=group("cli",[python],["actual_cli_workflow_and_database_compatibility"])
    launch=group("desktop_launch",[platform,
        check("configured_interpreter",observed(interpreter,"file_detected"),
              interpreter_guidance.get(interpreter,"Review the intended interpreter configuration.")),
        check("configured_data_directory",observed(directory,"directory_detected"),
              directory_guidance.get(directory,"Review the intended data directory configuration."))],
        ["configured_interpreter_execution","trusted_data_directory_isolation_and_writability","native_desktop_launch"])
    build=group("desktop_build",[platform]+[tool_check(n) for n in ("node","npm","rustc","cargo")],
        ["dependency_resolution_and_lockfiles","platform_native_libraries","frontend_and_rust_compilation"])
    media=group("media_processing",[tool_check(n) for n in ("ffmpeg","ffprobe")],
        ["tool_identity_and_versions","native_codec_and_fixture_validation"])
    transcription=group("local_transcription",[package_check(n) for n in ("faster-whisper","ctranslate2","av")],
        ["configured_runtime_identity","local_model_assets","actual_inference_and_resource_acceptance"])
    return [cli,launch,build,media,transcription]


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
        "prerequisite_groups":_prerequisite_groups(system,python_ok,tools,packages,
            configuration,directory_configuration),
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
