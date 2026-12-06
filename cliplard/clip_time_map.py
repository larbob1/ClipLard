"""Explicit coordinate domains for advisory clips; no media or database access."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ClipTimeMap:
    """Half-open source interval, with an independent zero-based clip clock.

    source_audio_ms is recorded transcript coverage, not probed media duration.
    """
    source_audio_ms:int
    source_start_ms:int
    source_end_ms:int

    def __post_init__(self):
        if (any(type(n) is not int for n in (self.source_audio_ms,self.source_start_ms,self.source_end_ms))
                or not 0<=self.source_start_ms<self.source_end_ms<=self.source_audio_ms<=7200000
                or not 1000<=self.duration_ms<=120000):
            raise ValueError("Invalid projection range")

    @property
    def duration_ms(self):
        return self.source_end_ms-self.source_start_ms

    def to_local(self,start_ms,end_ms):
        """Convert a fully contained source span; never clamp or invent timing."""
        if (type(start_ms) is not int or type(end_ms) is not int
                or not self.source_start_ms<=start_ms<end_ms<=self.source_end_ms):
            raise ValueError("Source span outside clip")
        return start_ms-self.source_start_ms,end_ms-self.source_start_ms

    def to_source(self,start_ms,end_ms):
        """Convert a fully contained clip-local span to original source time."""
        if (type(start_ms) is not int or type(end_ms) is not int
                or not 0<=start_ms<end_ms<=self.duration_ms):
            raise ValueError("Local span outside clip")
        return self.source_start_ms+start_ms,self.source_start_ms+end_ms

    def trim(self,start_ms,end_ms):
        """Create a nested clip map from local edit bounds, preserving origin."""
        start,end=self.to_source(start_ms,end_ms)
        return ClipTimeMap(self.source_audio_ms,start,end)

    def trim_relative_span(self,start_ms,end_ms,*,trim_start_ms,trim_end_ms):
        """Map complete original clip-local cue to trimmed local time.

        A partially intersecting cue is rejected; the caller must decide
        whether to omit it or regenerate it using complete recorded words.
        """
        trim=self.trim(trim_start_ms,trim_end_ms)
        return trim.to_local(*self.to_source(start_ms,end_ms))
