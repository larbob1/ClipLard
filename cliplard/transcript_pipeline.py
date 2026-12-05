"""Explicit one-shot verified local transcription; no model downloads or publishing."""
import json
from pathlib import Path
import time
from uuid import uuid4
import wave

from .campaigns import get_campaign
from .eligibility import local_processing_eligibility
from .media_tools import extract_audio
from .processing_input import verified_input, _permission
from .transcription import Transcript


def _audio_ms(path):
    with wave.open(str(path), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1,2,16000):
            raise ValueError("Unexpected audio format")
        duration = audio.getnframes() * 1000 // 16000
        if not 1 <= duration <= 600000:
            raise ValueError("Invalid audio coverage")
        return duration


def transcribe_local(conn, campaign_id, path, ffmpeg, provider, *, seconds=600, expected_permission=None, clock=time.time):
    """Persist a transcript of the extracted prefix only, with explicit provenance.

    Requires an idle connection and a trusted local provider. The optional local Whisper adapter is loaded only on explicit request.
    Caller owns the database transaction.
    """
    if conn.in_transaction:
        raise ValueError("Transcription requires an idle connection")
    path = Path(path)
    for field in (provider.name, provider.model):
        if not isinstance(field,str) or not field.strip() or len(field)>200:
            raise ValueError("Invalid provider identity")
    if type(provider.simulated) is not bool:
        raise ValueError("Invalid provider provenance")
    provenance = (provider.name, provider.model, provider.simulated)
    permission = _permission(conn,campaign_id,path)
    if expected_permission is not None and permission!=expected_permission:
        raise ValueError("Queued permission changed")
    with verified_input(conn,campaign_id,path,clock=clock) as snapshot:
        with extract_audio(ffmpeg,snapshot,seconds=seconds) as audio:
            coverage = _audio_ms(audio)
            transcript = provider.transcribe(audio)
            if not isinstance(transcript,Transcript) or transcript.audio_ms != coverage:
                raise ValueError("Transcript does not match extracted audio coverage")
            if provenance != (provider.name,provider.model,provider.simulated):
                raise ValueError("Provider identity changed")
            payload = json.dumps(transcript.to_dict(),ensure_ascii=False,allow_nan=False)
            if len(payload.encode("utf-8")) > 4*1024**2:
                raise ValueError("Transcript exceeds storage limit")
        if local_processing_eligibility(conn,campaign_id,path,now=int(clock())) != "eligible":
            raise ValueError("Permission changed during transcription")
        conn.execute("BEGIN IMMEDIATE")
        now = int(clock())
        current = _permission(conn,campaign_id,path)
        if (permission is None or current != permission or current[3] or
                now < current[1] or (current[2] is not None and now >= current[2]) or
                get_campaign(conn,campaign_id).paused):
            raise ValueError("Permission changed before transcript storage")
        # Verify original media again under the final transaction. This can hold
        # the writer lock during hashing; optimize in a later processing worker.
        if local_processing_eligibility(conn,campaign_id,path,now=now) != "eligible":
            raise ValueError("Media changed before transcript storage")
        transcript_id = uuid4().hex
        conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (transcript_id,campaign_id,str(path),permission[0],*provenance,
                      coverage,now,payload))
        return {"id":transcript_id,"audio_ms":coverage,"simulated":provenance[2],
                "segments":len(transcript.segments)}
