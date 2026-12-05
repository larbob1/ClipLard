"""Explicit bounded imports from local metadata files; never fetches a URL."""
from pathlib import Path
import stat

from .metadata import FixtureMetadataProvider
from .metadata_parsers import MAX_BYTES, parse_youtube, parse_video_rss
from .external_store import import_metadata


def import_file(conn, campaign_id, kind, path, filters, *, now, feed_id=None, limit=100):
    path = Path(path).expanduser()
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Expected regular metadata file")
    with path.open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    if kind == "youtube" and feed_id is None:
        entries = parse_youtube(payload)
    elif kind == "rss" and feed_id is not None:
        entries = parse_video_rss(payload, feed_id)
    else:
        raise ValueError("Invalid provider or feed ID")
    return import_metadata(conn, campaign_id, FixtureMetadataProvider(entries),
                           filters, now=now, limit=limit)
