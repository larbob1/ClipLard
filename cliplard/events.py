"""Structured diagnostics that omit raw paths, credentials and exception text."""
import json
import sys
from datetime import datetime, timezone

_EVENTS = {
    "discovery.completed": frozenset({"scanned"}),
    "status.completed": frozenset({"source_videos"}),
    "command.failed": frozenset(),
    "settings.completed": frozenset(),
    "backup.completed": frozenset(),
    "restore.completed": frozenset(),
    "campaign.completed": frozenset(),
    "source.completed": frozenset(),
    "jobs.completed": frozenset(),
    "metadata.completed": frozenset(),
    "permission.completed": frozenset(),
    "media.completed": frozenset(),
    "crop.completed": frozenset(),
    "transcription.completed": frozenset(),
    "highlights.completed": frozenset(),
    "candidates.completed": frozenset(),
    "render.completed": frozenset(),
    "hardware.completed": frozenset(),
    "resources.completed": frozenset(),
    "media_tasks.completed": frozenset(),
    "workflow.completed": frozenset(),
    "resources.deferred": frozenset(),
    "library.completed": frozenset(),
    "captions.completed": frozenset(),
}


def emit_event(event: str, **counts: int) -> None:
    if not isinstance(event,str) or event not in _EVENTS or counts.keys() != _EVENTS[event]:
        raise ValueError("Unsupported diagnostic event or fields")
    if any(type(value) is not int or not 0 <= value <= 9007199254740991 for value in counts.values()):
        raise ValueError("Diagnostic counts must be nonnegative integers")
    record = {"timestamp": datetime.now(timezone.utc).isoformat(),
              "event": event, **counts}
    print(json.dumps(record, separators=(",", ":")), file=sys.stderr)
