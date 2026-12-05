"""Read-only encoder inventory and explicit synthetic GPU preflight."""
import re

from .media_tools import _run, _tool
from .render_profiles import get_profile, NVENC_FALLBACK


def encoder_args(encoder):
    if encoder=="libx264":
        return ["-c:v","libx264","-preset","fast","-crf","23",
                "-maxrate","8M","-bufsize","16M","-pix_fmt","yuv420p"]
    if encoder=="h264_nvenc":
        return ["-c:v","h264_nvenc","-preset","p4","-rc","vbr","-cq","23",
                "-b:v","5M","-maxrate","8M","-bufsize","16M","-pix_fmt","yuv420p"]
    raise ValueError("Unknown video encoder")


def inspect_encoders(ffmpeg):
    executable=_tool(ffmpeg)
    data=_run([executable,"-hide_banner","-encoders"],15,1024*1024)
    names=set()
    for line in data.decode("utf-8",errors="replace").splitlines():
        match=re.match(r"^\s*V[.A-Z]{5}\s+([A-Za-z0-9_]+)\s",line)
        if match:
            names.add(match.group(1))
    return {"libx264_listed":"libx264" in names,
            "h264_nvenc_listed":"h264_nvenc" in names}


def probe_nvenc(ffmpeg,inventory=None):
    """Test an actual tiny synthetic encode, not merely the encoder list."""
    executable=_tool(ffmpeg)
    if inventory is None:
        inventory=inspect_encoders(ffmpeg)
    if not inventory["h264_nvenc_listed"]:
        return "not_listed"
    try:
        _run([executable,"-hide_banner","-v","error","-nostdin",
              "-f","lavfi","-i","color=c=black:s=1080x1920:r=25",
              "-frames:v","2","-an",*encoder_args("h264_nvenc"),"-f","null","-"],20,8192)
    except ValueError:
        return "preflight_failed"
    return "preflight_passed"


def hardware_status(ffmpeg,*,test_gpu=False):
    if type(test_gpu) is not bool:
        raise ValueError("Invalid hardware probe request")
    inventory=inspect_encoders(ffmpeg)
    return {**inventory,"nvenc_runtime":probe_nvenc(ffmpeg,inventory) if test_gpu else "not_tested"}


def select_profile(ffmpeg,requested,*,allow_cpu_fallback=False):
    layout=get_profile(requested)
    if type(allow_cpu_fallback) is not bool:
        raise ValueError("Invalid fallback setting")
    if layout.encoder=="libx264":
        if allow_cpu_fallback:
            raise ValueError("Fallback applies only to NVENC profiles")
        return requested,False
    inventory=inspect_encoders(ffmpeg)
    if probe_nvenc(ffmpeg,inventory)=="preflight_passed":
        return requested,False
    if allow_cpu_fallback and inventory["libx264_listed"]:
        return NVENC_FALLBACK[requested],True
    raise ValueError("NVENC preflight failed; no eligible CPU fallback")
