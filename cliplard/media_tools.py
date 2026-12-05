"""Local media inspection and bounded PCM extraction using trusted tools."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import os
import signal
import threading
import tempfile
import time
import wave

from .campaigns import get_campaign
from .eligibility import local_processing_eligibility
from .processing_input import verified_input, _permission

FORMATS = {".mp4": "mov", ".mov": "mov", ".m4v": "mov",
           ".mkv": "matroska", ".webm": "matroska", ".avi": "avi"}


def _tool(path):
    path = Path(path)
    if not path.is_absolute() or not path.is_file():
        raise ValueError("Configure an absolute trusted media executable")
    if __import__("os").name == "nt" and path.suffix.lower() != ".exe":
        raise ValueError("Expected executable")
    return str(path)


def _input(path):
    path = Path(path)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Expected local media snapshot")
    demuxer = FORMATS.get(path.suffix.lower())
    if demuxer is None:
        raise ValueError("Unsupported container")
    args = ["-protocol_whitelist", "file", "-format_whitelist", demuxer,
            "-max_streams", "32", "-f", demuxer]
    if demuxer == "mov":
        args.extend(["-enable_drefs", "0", "-use_absolute_path", "0"])
    return args + ["-i", str(path)]


MAX_CAPTURE_BYTES=32*1024*1024


def _run(args, timeout, max_output, *, cwd=None, cancelled=None):
    """Bound stdout while running; reap the trusted child on every exit.

    POSIX failures also signal the dedicated process group. Windows cleanup
    covers the direct child only; trusted tools must not spawn detached workers.
    Cancellation is cooperative via a caller-supplied nonblocking predicate.
    """
    if (type(timeout) not in (int,float) or not math.isfinite(timeout) or not 0<timeout<=600
            or type(max_output) is not int or not 0<=max_output<=MAX_CAPTURE_BYTES
            or (cancelled is not None and not callable(cancelled))):
        raise ValueError("Invalid media execution bounds")
    if cancelled is not None and cancelled():
        raise ValueError("Media tool cancelled")
    deadline=time.monotonic()+timeout
    try:
        child=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL,cwd=cwd,bufsize=0,
                               start_new_session=(os.name=="posix"))
    except OSError as exc:
        raise ValueError("Media tool failed or timed out") from exc
    capture=bytearray()
    done=threading.Event()
    failed=threading.Event()
    overflow=threading.Event()

    def read():
        try:
            with child.stdout as stream:
                while True:
                    chunk=stream.read(min(65536,max_output-len(capture)+1))
                    if not chunk:
                        break
                    if len(capture)+len(chunk)>max_output:
                        overflow.set()
                        break
                    capture.extend(chunk)
        except Exception:
            failed.set()
        finally:
            done.set()

    reader=threading.Thread(target=read,name="cliplard-media-reader",daemon=True)
    success=False
    started=False
    try:
        reader.start()
        started=True
        while True:
            if overflow.is_set():
                raise ValueError("Media tool output exceeded limit")
            if failed.is_set():
                raise ValueError("Media tool output read failed")
            if cancelled is not None and cancelled():
                raise ValueError("Media tool cancelled")
            remaining=deadline-time.monotonic()
            if remaining<=0:
                raise ValueError("Media tool failed or timed out")
            if done.is_set() and child.poll() is not None:
                if child.returncode!=0:
                    raise ValueError("Media tool failed or timed out")
                success=True
                return bytes(capture)
            if not done.is_set():
                done.wait(min(.05,remaining))
            else:
                time.sleep(min(.05,remaining))
    finally:
        if not success:
            if os.name=="posix":
                try:
                    os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except OSError:
                    if child.poll() is None:
                        child.kill()
            elif child.poll() is None:
                child.kill()
        # The direct process must be reaped before releasing media ownership.
        child.wait()
        if started:
            reader.join(timeout=2)
        else:
            child.stdout.close()


@dataclass(frozen=True)
class MediaInfo:
    duration_seconds: float
    width: int
    height: int
    frame_rate: float | None
    has_audio: bool

    def to_dict(self):
        return asdict(self)


def parse_probe(payload):
    try:
        data = json.loads(payload)
        streams = data["streams"]
        if not isinstance(streams, list) or len(streams) > 32:
            raise ValueError("Invalid streams")
        video = next(s for s in streams if s["codec_type"] == "video"
                     and not s.get("disposition", {}).get("attached_pic", 0))
        duration = float(data["format"]["duration"])
        width, height = video["width"], video["height"]
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid duration")
        if any(type(n) is not int or not 1 <= n <= 16384 for n in (width, height)):
            raise ValueError("Invalid dimensions")
        rate = video.get("avg_frame_rate")
        fps = None if rate in (None, "0/0", "0/1") else float(Fraction(rate))
        if fps is not None and (not math.isfinite(fps) or not 0 < fps <= 1000):
            raise ValueError("Invalid frame rate")
        return MediaInfo(duration, width, height, fps,
                         any(s["codec_type"] == "audio" for s in streams))
    except (KeyError, TypeError, StopIteration, ArithmeticError, ValueError, AttributeError) as exc:
        raise ValueError("Invalid or unsupported media metadata") from exc


def probe_snapshot(ffprobe, snapshot):
    args = [_tool(ffprobe), "-v", "error", *_input(snapshot),
            "-show_entries", "format=duration:stream=codec_type,width,height,avg_frame_rate:stream_disposition=attached_pic",
            "-of", "json"]
    return parse_probe(_run(args, 30, 1024 * 1024))


@contextmanager
def extract_audio(ffmpeg, snapshot, *, seconds=600):
    """Extract at most the requested first seconds as 16kHz mono PCM WAV.

    Output is temporary, not a complete transcript input for longer media.
    """
    if type(seconds) is not int or not 1 <= seconds <= 600:
        raise ValueError("Invalid extraction duration")
    max_bytes = seconds * 32000
    args = [_tool(ffmpeg), "-hide_banner", "-v", "error", "-nostdin",
            *_input(snapshot), "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-t", str(seconds), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
            "-f", "s16le", "pipe:1"]
    pcm = _run(args, 180, max_bytes)
    if not pcm or len(pcm) % 2:
        raise ValueError("Invalid extracted audio")
    with tempfile.TemporaryDirectory(prefix="cliplard-audio-") as directory:
        path = Path(directory) / "audio.wav"
        with wave.open(str(path), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(16000)
            output.writeframes(pcm)
        yield path


def inspect_media(conn, campaign_id, path, ffprobe, *, clock=time.time):
    """Inspect eligible local media only; revalidate after the subprocess."""
    permission = _permission(conn, campaign_id, path)
    with verified_input(conn, campaign_id, path, clock=clock) as snapshot:
        info = probe_snapshot(ffprobe, snapshot)
        if (get_campaign(conn, campaign_id).paused or
                _permission(conn, campaign_id, path) != permission or
                local_processing_eligibility(conn, campaign_id, path, now=int(clock())) != "eligible"):
            raise ValueError("Permission changed during inspection")
        return info
