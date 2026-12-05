"""Explicit bounded imports from local metadata files; never fetches a URL."""
from pathlib import Path
import stat

from .metadata import FixtureMetadataProvider
from .metadata_parsers import MAX_BYTES
from .provider_contracts import parse_metadata_document
from .external_store import import_metadata


def import_file(conn, campaign_id, kind, path, filters, *, now, feed_id=None, limit=100):
    path = Path(path).expanduser()
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Expected regular metadata file")
    with path.open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    entries = parse_metadata_document(kind,payload,feed_id=feed_id)
    return import_metadata(conn, campaign_id, FixtureMetadataProvider(entries),
                           filters, now=now, limit=limit)
