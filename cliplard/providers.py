"""Provider boundaries. Discovery does not grant acquisition or reuse rights."""
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Protocol

from .discovery import discover_local


@dataclass(frozen=True)
class DiscoveryCandidate:
    provider: str
    source_id: str
    local_path: Path | None = None


class DiscoveryProvider(Protocol):
    def discover(self) -> Iterable[DiscoveryCandidate]: ...


@dataclass(frozen=True)
class LocalDiscoveryProvider:
    root: Path

    def discover(self) -> Iterable[DiscoveryCandidate]:
        for path in discover_local(self.root):
            yield DiscoveryCandidate("local", str(path), path)


@dataclass(frozen=True)
class MockDiscoveryProvider:
    candidates: tuple[DiscoveryCandidate, ...]

    def discover(self) -> Iterable[DiscoveryCandidate]:
        return iter(self.candidates)


@dataclass(frozen=True)
class PublishDraft:
    job_id: str
    clip_id: str
    account_id: str

    def __post_init__(self):
        if any(not value.strip() for value in (self.job_id, self.clip_id, self.account_id)):
            raise ValueError("Draft identifiers must not be empty")


@dataclass(frozen=True)
class DryRunResult:
    job_id: str
    simulated: bool = True
    published: bool = False


class PublishingPreviewProvider(Protocol):
    def preview(self, draft: PublishDraft) -> DryRunResult: ...


class MockPublishingProvider:
    """A preview-only fake. Never opens a file, connects or uploads."""

    def preview(self, draft: PublishDraft) -> DryRunResult:
        return DryRunResult(draft.job_id)
