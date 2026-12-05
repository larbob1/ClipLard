"""Local discovery records metadata only and never infers permission."""
import os
from pathlib import Path
from typing import Callable, Iterator

VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"})

def _raise_walk_error(error: OSError) -> None:
    raise error


def discover_local(root: Path, *, on_progress: Callable[[], None] | None = None) -> Iterator[Path]:
    root = root.expanduser().resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(str(root))
    for directory, subdirs, names in os.walk(root, followlinks=False, onerror=_raise_walk_error):
        if on_progress is not None:
            on_progress()
        folder = Path(directory)
        subdirs[:] = sorted(d for d in subdirs if not (folder / d).is_symlink())
        for name in sorted(names):
            if on_progress is not None:
                on_progress()
            path = folder / name
            if path.suffix.lower() in VIDEO_SUFFIXES and not path.is_symlink() and path.is_file():
                yield path
