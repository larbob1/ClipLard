"""Experimental explicit configured-window orchestration; no cache reuse."""
import math
import re
import time

from .long_transcription import _run,_plan,_identity,_eligible,work_window
from .local_models import preference,verified_preference,_row
from .transcription_runtime_review import review as review_runtime
from .whisper_adapter import LocalWhisper
from .media_tools import probe_snapshot
from .resources import ModelMemoryEstimate


class _ExecutionGuard:
    def __init__(self,conn,run,selected,row,config,ffmpeg,ffprobe,digest,clock):
        self.conn,self.run,self.selected,self.row,self.config=conn,run,selected,row,config
        self.ffmpeg,self.ffprobe,self.digest,self.clock=ffmpeg,ffprobe,digest,clock

    def check_locked(self,run):
        if (run!=self.run or preference(self.conn,run["campaign_id"])["preference"]!=self.selected
                or _row(self.conn,self.row[0])!=self.row):
            raise ValueError("Run or model registration changed")

    def verify(self):
        cid,rid=self.run["campaign_id"],self.run["id"]
        self.check_locked(_run(self.conn,cid,rid))
        config,digest=verified_preference(self.conn,cid)
        if config!=self.config or digest!=self.run["config_sha256"]:
            raise ValueError("Model configuration changed")
        runtime=review_runtime(self.ffmpeg,self.ffprobe,confirmed=True,expected_sha256=self.digest)
        if not runtime["package_metadata_complete"]:
            raise ValueError("Required inference package metadata missing")
        self.check_locked(_run(self.conn,cid,rid))
        _eligible(self.conn,self.run,self.clock)

    def check_snapshot(self,snapshot):
        self.verify()
        info=probe_snapshot(self.ffprobe,snapshot)
        if (info.has_audio is not True or not math.isfinite(info.duration_seconds)
                or not 0<info.duration_seconds<=7200.001
                or round(info.duration_seconds*1000)!=self.run["total_ms"]):
            raise ValueError("Source container duration or audio mismatch")
        self.verify()


class _GuardedProvider:
    name="faster-whisper"
    simulated=False

    def __init__(self,guard):
        self.guard=guard
        self.model=guard.config.model_label
        self.provider=LocalWhisper(guard.config)

    def transcribe(self,audio):
        # Extraction has already required exact PCM bytes. Check again before
        # model load and after inference; discard results on observed drift.
        self.guard.verify()
        result=self.provider.transcribe(audio)
        self.guard.verify()
        return result


def work_configured(conn,campaign_id,run_id,index,ffmpeg,ffprobe,sample,*,expected_attempts,
                    expected_config_sha256,expected_review_sha256,ram_bytes,vram_bytes,
                    confirmed=False,clock=time.time):
    if (conn.in_transaction or confirmed is not True or type(index) is not int
            or type(expected_attempts) is not int or not 0<=expected_attempts<3
            or any(not isinstance(v,str) or not re.fullmatch(p,v) for v,p in (
                (campaign_id,r"[0-9a-f]{32}"),(run_id,r"[0-9a-f]{32}"),
                (expected_config_sha256,r"[0-9a-f]{64}"),(expected_review_sha256,r"[0-9a-f]{64}")))):
        raise ValueError("Explicit experimental window execution required")
    run=_run(conn,campaign_id,run_id)
    if (run["provider"]!="faster-whisper" or run["simulated"]!=0
            or run["config_sha256"]!=expected_config_sha256 or not 0<=index<len(_plan(run))):
        raise ValueError("Run or reviewed configuration mismatch")
    selected=preference(conn,campaign_id)["preference"]
    if selected is None or selected["config_sha256"]!=expected_config_sha256:
        raise ValueError("Model preference changed")
    row=_row(conn,selected["model_id"])
    config,digest=verified_preference(conn,campaign_id)
    if _identity("faster-whisper",config.model_label,False,config.device,digest)!=tuple(
            run[k] for k in ("provider","model","config_sha256","simulated","device")):
        raise ValueError("Run model configuration changed")
    estimate=ModelMemoryEstimate(digest,config.device,ram_bytes,vram_bytes)
    guard=_ExecutionGuard(conn,run,selected,row,config,ffmpeg,ffprobe,expected_review_sha256,clock)
    guard.verify()
    result=work_window(conn,campaign_id,run_id,index,ffmpeg,_GuardedProvider(guard),sample,
        config_sha256=digest,device=config.device,confirmed=True,clock=clock,
        expected_attempts=expected_attempts,memory_estimate=estimate,execution_guard=guard)
    return {**result,"experimental":True,"runtime_review_sha256":expected_review_sha256,
            "runtime_verified":False,"seek_accuracy_verified":False,"cache_authorized":False,
            "memory_estimate_source":"caller_supplied"}
