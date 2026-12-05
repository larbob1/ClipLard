"""Validated transcript retrieval for local processing, never publication."""
from dataclasses import dataclass
import json
import time

from .campaigns import get_campaign
from .eligibility import local_processing_eligibility
from .processing_input import _permission
from .transcription import Transcript, Segment, Word


@dataclass(frozen=True)
class StoredTranscript:
    id: str
    source_sha256: str
    provider: str
    model: str
    transcript: Transcript


def decode_transcript(payload):
    try:
        if not isinstance(payload, str) or len(payload.encode("utf-8")) > 4*1024**2:
            raise ValueError("Invalid stored payload size")
        value = json.loads(payload)
        if not isinstance(value["segments"], list) or len(value["segments"]) > 10000:
            raise ValueError("Invalid segment collection")
        segments = []
        for s in value["segments"]:
            if not isinstance(s["words"], list) or len(s["words"]) > 2000:
                raise ValueError("Invalid word collection")
            words = tuple(Word(w["start_ms"], w["end_ms"], w["text"]) for w in s["words"])
            segments.append(Segment(s["start_ms"], s["end_ms"], s["text"], words))
        return Transcript(value["language"], value["audio_ms"], tuple(segments), value.get("language_confidence"))
    except (KeyError, TypeError, UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("Invalid stored transcript") from exc


def load_for_processing(conn, campaign_id, transcript_id, *, clock=time.time):
    """Fail closed for stale, simulated, revoked or cross-campaign records.

    A result is a point-in-time check; downstream workers must verify again.
    """
    if conn.in_transaction:
        raise ValueError("Transcript retrieval requires an idle connection")
    return _load_checked(conn, campaign_id, transcript_id, clock=clock)


def _load_checked(conn, campaign_id, transcript_id, *, clock):
    """Internal reader also usable within a caller-owned write transaction."""
    row = conn.execute("""SELECT path,source_sha256,provider,model,simulated,
        audio_ms,created_at,payload_json FROM transcripts WHERE id=? AND campaign_id=?""",
        (transcript_id,campaign_id)).fetchone()
    if row is None or row[4] != 0 or row[2] == "fixture":
        raise ValueError("No production transcript available")
    path,digest,provider,model,_,coverage,created,payload = row
    permission = _permission(conn,campaign_id,path)
    if (get_campaign(conn,campaign_id).paused or permission is None or
            permission[0] != digest or created < permission[1] or
            local_processing_eligibility(conn,campaign_id,path,now=int(clock())) != "eligible"):
        raise ValueError("Transcript no longer eligible")
    transcript = decode_transcript(payload)
    if transcript.audio_ms != coverage:
        raise ValueError("Stored coverage mismatch")
    if (_permission(conn,campaign_id,path) != permission or
            get_campaign(conn,campaign_id).paused or
            local_processing_eligibility(conn,campaign_id,path,now=int(clock())) != "eligible"):
        raise ValueError("Transcript permission changed")
    return StoredTranscript(transcript_id,digest,provider,model,transcript)
