"""Optional, explicitly local Faster-Whisper inference adapter."""
from dataclasses import dataclass
from itertools import islice
import math
from pathlib import Path
import re
import wave

from .transcription import Word, Segment, Transcript

_REQUIRED = ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json")


@dataclass(frozen=True)
class WhisperConfig:
    directory: Path
    model_label: str
    device: str = "cpu"
    compute_type: str = "int8"
    cpu_threads: int = 4
    language: str | None = None
    beam_size: int = 5

    def __post_init__(self):
        directory = Path(self.directory)
        if not directory.is_absolute() or not directory.is_dir():
            raise ValueError("Expected an absolute installed model directory")
        for name in _REQUIRED:
            file = directory / name
            if not file.is_file() or file.stat().st_size == 0:
                raise ValueError("Incomplete local model assets")
        if not isinstance(self.model_label, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", self.model_label):
            raise ValueError("Invalid model label")
        allowed = {"cpu": {"int8", "float32"}, "cuda": {"float16", "int8_float16", "float32"}}
        if self.device not in allowed or self.compute_type not in allowed[self.device]:
            raise ValueError("Unsupported device or compute type")
        if type(self.cpu_threads) is not int or not 1 <= self.cpu_threads <= 32:
            raise ValueError("Invalid CPU thread limit")
        if type(self.beam_size) is not int or not 1 <= self.beam_size <= 10:
            raise ValueError("Invalid beam size")
        if self.language is not None and (not isinstance(self.language,str) or
                not re.fullmatch(r"[a-z]{2,3}", self.language)):
            raise ValueError("Invalid language code")


def _ms(value):
    if type(value) not in (float,int) or not math.isfinite(value) or value < 0:
        raise ValueError("Invalid inference timestamp")
    return round(value*1000)


class LocalWhisper:
    name = "faster-whisper"
    simulated = False

    def __init__(self, config: WhisperConfig):
        self.config = config
        self.model = config.model_label
        self._engine = None

    def _load(self):
        # Revalidate the assets before importing or loading the optional engine.
        self.config.__post_init__()
        try:
            from faster_whisper import WhisperModel
            return WhisperModel(str(self.config.directory), device=self.config.device,
                compute_type=self.config.compute_type, cpu_threads=self.config.cpu_threads,
                num_workers=1, local_files_only=True)
        except Exception as exc:
            raise ValueError("Local Whisper initialization failed") from exc

    def transcribe(self, audio: Path) -> Transcript:
        try:
            with wave.open(str(audio),"rb") as stream:
                if (stream.getnchannels(),stream.getsampwidth(),stream.getframerate()) != (1,2,16000):
                    raise ValueError("Expected prepared mono PCM")
                coverage = stream.getnframes()*1000//16000
            if not 1 <= coverage <= 600000:
                raise ValueError("Unsupported audio coverage")
            if self._engine is None:
                self._engine = self._load()
            items, info = self._engine.transcribe(str(audio), language=self.config.language,
                task="transcribe", beam_size=self.config.beam_size, word_timestamps=True,
                vad_filter=False, condition_on_previous_text=False)
            segments = []
            for item in islice(items,10001):
                if len(segments)>=10000:
                    raise ValueError("Too many segments")
                start,end = _ms(item.start),_ms(item.end)
                text = item.text.strip()
                if not text:
                    continue
                words = []
                for word in islice(item.words or (),2001):
                    if len(words)>=2000:
                        raise ValueError("Too many words")
                    # Do not fabricate timestamps for malformed model outputs.
                    words.append(Word(_ms(word.start),_ms(word.end),word.word.strip()))
                segments.append(Segment(start,end,text,tuple(words)))
            # A forced language is not a measured language identification.
            confidence = getattr(info,'language_probability',None) if self.config.language is None else None
            return Transcript(info.language,coverage,tuple(segments),confidence)
        except Exception as exc:
            raise ValueError("Local Whisper inference failed or returned invalid timestamps") from exc
