"""Local media inspection and bounded PCM extraction using trusted tools."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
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


def _run(args, timeout, max_output, *, cwd=None):
    """Run fixed arguments, with no shell, stdin or raw diagnostic output."""
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=timeout, check=True, cwd=cwd)
    except (subprocess.SubprocessError, OSError) as exc:
        raise ValueError("Media tool failed or timed out") from exc
    if len(result.stdout) > max_output:
        raise ValueError("Media tool output exceeded limit")
    return result.stdout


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
