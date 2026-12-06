"""Bounded read-only timing review of exact recorded transcript or complete long run."""
import time

from . import publication_inspection,publication_drafts as drafts,transcript_quality as quality
from .desktop_validation import parse_request
from .transcript_reader import _load_checked
from .long_transcription import _merged_run_locked
from .scheduler_config import _epoch

MAX_INPUT=512
_FIELDS={"mode","campaign_id","record_id"}


def report(data_dir,raw,*,clock=time.time):
    request=parse_request(raw,MAX_INPUT)
    if (not isinstance(request,dict) or set(request)!=_FIELDS
            or request["mode"] not in ("transcript","long_run")):
        raise ValueError("Invalid transcript quality selection")
    cid,identifier=request["campaign_id"],request["record_id"]
    drafts._id(cid);drafts._id(identifier)
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            journal=None
            if request["mode"]=="transcript":
                # Refuse oversized payloads before the existing decoder fetches text.
                row=conn.execute("""SELECT length(CAST(payload_json AS BLOB))
                    FROM transcripts WHERE campaign_id=? AND id=?""",(cid,identifier)).fetchone()
                if row is None or row[0] is None or not 0<row[0]<=4*1024**2:
                    raise ValueError("Transcript missing or oversized")
                stored=_load_checked(conn,cid,identifier,clock=lambda:now)
                result=quality.diagnose(stored.transcript)
                simulated=False
            else:
                _,merged=_merged_run_locked(conn,cid,identifier,clock=lambda:now)
                result=quality.diagnose(merged["merged"])
                simulated=merged["simulated"]
                journal=merged["journal_sha256"]
            # The language field is metadata, not speech content. Refuse unsafe display.
            from .desktop_validation import safe_text
            if not safe_text(result["language"],35) or not result["language"].strip():
                raise ValueError("Invalid transcript language metadata")
            return {"schema_version":1,"mode":request["mode"],"campaign_id":cid,
                    "record_id":identifier,"observed_at":now,"simulated":simulated,
                    "journal_sha256":journal,"quality":result,
                    "thresholds":{"short_word_ms":quality.SHORT_WORD_MS,"long_word_ms":quality.LONG_WORD_MS,
                                  "long_gap_ms":quality.GAP_MS,"low_language_confidence":quality.LOW_LANGUAGE_CONFIDENCE,
                                  "max_indicators":quality.MAX_FLAGS},
                    "read_only":True,"record_eligibility_checked":True,
                    "speech_accuracy_verified":False,"silence_verified":False,
                    "translation_accuracy_verified":False,"text_rewritten":False,
                    "model_inference_performed":False,"publishing_enabled":False}
