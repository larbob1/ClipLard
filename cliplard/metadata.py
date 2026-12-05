"""Metadata-only discovery contracts. No network, downloads or eligibility decisions."""
from dataclasses import dataclass
from typing import Iterable, Protocol


@dataclass(frozen=True)
class VideoMetadata:
    provider: str
    source_id: str
    creator_id: str
    title: str
    description: str = ""
    duration_seconds: int | None = None

    def __post_init__(self):
        for value in (self.provider, self.source_id, self.creator_id, self.title):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Required metadata field missing")
        if not isinstance(self.description, str):
            raise ValueError("Invalid description")
        if self.duration_seconds is not None and (
            type(self.duration_seconds) is not int or self.duration_seconds < 0
        ):
            raise ValueError("Invalid duration")

    @property
    def identity(self):
        return self.provider, self.source_id

    @property
    def rights_status(self):
        # A provider response cannot establish reuse authorization.
        return "unverified"


class MetadataProvider(Protocol):
    def discover(self) -> Iterable[VideoMetadata]: ...


@dataclass(frozen=True)
class FixtureMetadataProvider:
    entries: tuple[VideoMetadata, ...]

    def discover(self) -> Iterable[VideoMetadata]:
        return iter(self.entries)


@dataclass(frozen=True)
class MetadataFilter:
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    allowed_creators: tuple[tuple[str, str], ...] = ()
    blocked_creators: tuple[tuple[str, str], ...] = ()
    min_duration: int | None = None
    max_duration: int | None = None

    def __post_init__(self):
        for terms in (self.include, self.exclude):
            if not isinstance(terms, tuple) or any(not isinstance(t, str) or not t.strip() for t in terms):
                raise ValueError("Invalid keywords")
        for creators in (self.allowed_creators, self.blocked_creators):
            if not isinstance(creators, tuple) or any(
                not isinstance(c, tuple) or len(c) != 2 or
                any(not isinstance(v, str) or not v.strip() for v in c)
                for c in creators
            ):
                raise ValueError("Invalid creator identity")
        for duration in (self.min_duration, self.max_duration):
            if duration is not None and (type(duration) is not int or duration < 0):
                raise ValueError("Invalid duration limit")
        if self.min_duration is not None and self.max_duration is not None and self.min_duration > self.max_duration:
            raise ValueError("Invalid duration range")

    def matches(self, video: VideoMetadata) -> bool:
        creator = (video.provider, video.creator_id)
        if creator in self.blocked_creators or (self.allowed_creators and creator not in self.allowed_creators):
            return False
        text = (video.title + "\n" + video.description).casefold()
        if self.include and not any(term.strip().casefold() in text for term in self.include):
            return False
        if any(term.strip().casefold() in text for term in self.exclude):
            return False
        if self.min_duration is not None and (video.duration_seconds is None or video.duration_seconds < self.min_duration):
            return False
        if self.max_duration is not None and (video.duration_seconds is None or video.duration_seconds > self.max_duration):
            return False
        return True


def select_metadata(provider: MetadataProvider, filters: MetadataFilter, *, limit: int = 100):
    """Bound the number of entries examined, with first-occurrence deduplication."""
    from itertools import islice
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("Invalid discovery limit")
    seen = set()
    for video in islice(provider.discover(), limit):
        if video.identity in seen:
            continue
        seen.add(video.identity)
        if filters.matches(video):
            yield video
