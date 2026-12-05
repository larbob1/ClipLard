"""Local resource telemetry and deterministic admission policy.

Missing measurements are explicitly unknown. No process names or user activity
are collected; gaming/idle context is supplied by the caller, not inferred.
"""
import ctypes
from dataclasses import asdict, dataclass
import math
from pathlib import Path
import shutil
import sys
import time

from .media_tools import _run, _tool
from .settings import DEFAULTS, validate

GIB=1024**3


def _number(value, maximum=None):
    return (type(value) in (int,float) and math.isfinite(value) and value>=0 and
            (maximum is None or value<=maximum))


@dataclass(frozen=True)
class Resources:
    free_disk_bytes: int | None = None
    free_ram_bytes: int | None = None
    cpu_percent: float | None = None
    gpu_percent: float | None = None
    gpu_free_vram_bytes: int | None = None
    gaming: bool | None = None
    idle: bool | None = None

    def __post_init__(self):
        for field in ("free_disk_bytes","free_ram_bytes","gpu_free_vram_bytes"):
            value=getattr(self,field)
            if value is not None and (type(value) is not int or value<0):
                raise ValueError("Invalid memory/disk measurement")
        for field in ("cpu_percent","gpu_percent"):
            value=getattr(self,field)
            if value is not None and not _number(value,100):
                raise ValueError("Invalid utilization")
        for field in ("gaming","idle"):
            value=getattr(self,field)
            if value is not None and type(value) is not bool:
                raise ValueError("Invalid activity measurement")


def _linux_ram():
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if line.startswith("MemAvailable:"):
            fields=line.split()
            if len(fields)==3 and fields[2]=="kB":
                return int(fields[1])*1024
    return None


def _windows_ram():
    class MemoryStatus(ctypes.Structure):
        _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[
            (name,ctypes.c_ulonglong) for name in ("total_phys","avail_phys",
            "total_page","avail_page","total_virtual","avail_virtual","avail_extended")]
    status=MemoryStatus()
    status.length=ctypes.sizeof(status)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return int(status.avail_phys)
    return None


def _cpu_sample():
    if sys.platform.startswith("linux"):
        parts=Path("/proc/stat").read_text(encoding="ascii").splitlines()[0].split()
        if parts[0]!="cpu" or len(parts)<5:
            raise ValueError("Invalid CPU sample")
        values=[int(n) for n in parts[1:9]]
        return sum(values),values[3]+(values[4] if len(values)>4 else 0)
    if sys.platform=="win32":
        idle,kernel,user=(ctypes.c_ulonglong() for _ in range(3))
        if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle),ctypes.byref(kernel),ctypes.byref(user)):
            return kernel.value+user.value,idle.value
    return None


def _cpu_percent():
    first=_cpu_sample()
    if first is None:
        return None
    time.sleep(.15)
    second=_cpu_sample()
    if second is None:
        return None
    total=second[0]-first[0]
    idle=second[1]-first[1]
    if total<=0 or not 0<=idle<=total:
        return None
    return round(100*(total-idle)/total,1)


def _gpu_sample(executable):
    # Aggregate conservatively across visible NVIDIA GPUs; no device names/IDs.
    data=_run([_tool(executable),"--query-gpu=utilization.gpu,memory.free",
               "--format=csv,noheader,nounits"],10,8192)
    rows=[]
    for line in data.decode("ascii").splitlines():
        parts=line.split(",")
        if len(parts)!=2:
            raise ValueError("Invalid GPU measurement")
        utilization,free=(int(p.strip()) for p in parts)
        if not 0<=utilization<=100 or free<0:
            raise ValueError("Invalid GPU measurement")
        rows.append((utilization,free*1024**2))
    if not rows:
        return None,None
    return max(r[0] for r in rows),min(r[1] for r in rows)


def sample_resources(directory,*,nvidia_smi=None,gaming=None,idle=None):
    """Sample only the requested data volume; other volumes need separate checks."""
    disk=ram=cpu=gpu=vram=None
    try:
        disk=shutil.disk_usage(directory).free
    except OSError:
        pass
    try:
        if sys.platform.startswith("linux"):
            ram=_linux_ram()
        elif sys.platform=="win32":
            ram=_windows_ram()
    except (OSError,ValueError,AttributeError):
        pass
    try:
        cpu=_cpu_percent()
    except (OSError,ValueError,AttributeError,IndexError):
        pass
    if nvidia_smi is not None:
        try:
            gpu,vram=_gpu_sample(nvidia_smi)
        except (OSError,ValueError):
            pass
    return Resources(disk,ram,cpu,gpu,vram,gaming,idle)


def admission(settings,sample,*,running=0,requires_gpu=False):
    """Return stable reason codes. Unknown required measurements block admission."""
    if not isinstance(sample,Resources) or type(running) is not int or running<0 or type(requires_gpu) is not bool:
        raise ValueError("Invalid admission input")
    for key in DEFAULTS:
        validate(key,settings[key])
    reasons=[]
    mode=settings["resource_mode"]
    cap=min(settings["max_local_jobs"],1) if mode in ("eco","idle_only") else settings["max_local_jobs"]
    if running>=cap:
        reasons.append("worker_limit")
    if mode=="gaming" or (settings["pause_while_gaming"] and sample.gaming is True):
        reasons.append("gaming")
    if mode=="idle_only" and sample.idle is not True:
        reasons.append("idle_not_confirmed")
    for value,minimum,label in ((sample.free_disk_bytes,settings["min_free_disk_gb"]*GIB,"disk"),
                                (sample.free_ram_bytes,settings["min_free_ram_gb"]*GIB,"ram")):
        if value is None:
            reasons.append(label+"_unknown")
        elif value<minimum:
            reasons.append(label+"_low")
    cpu_limit={"eco":50,"balanced":85,"idle_only":25}.get(mode)
    if cpu_limit is not None:
        if sample.cpu_percent is None:
            reasons.append("cpu_unknown")
        elif sample.cpu_percent>=cpu_limit:
            reasons.append("cpu_busy")
    if requires_gpu:
        if sample.gpu_percent is None:
            reasons.append("gpu_unknown")
        elif sample.gpu_percent>=settings["gpu_busy_percent"]:
            reasons.append("gpu_busy")
        if sample.gpu_free_vram_bytes is None:
            reasons.append("vram_unknown")
        elif sample.gpu_free_vram_bytes<GIB:
            reasons.append("vram_low")
    return {"allowed":not reasons,"reasons":reasons,"worker_limit":cap}


def resource_status(settings,sample,*,running=0):
    return {"measurements":asdict(sample),
            "cpu_admission":admission(settings,sample,running=running),
            "gpu_admission":admission(settings,sample,running=running,requires_gpu=True)}
