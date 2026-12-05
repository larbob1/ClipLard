"""Read-only timing diagnostics for validated local transcripts.

Thresholds are review heuristics, not an accuracy estimate or a voice activity
detector. Never rewrite source text, infer speech in gaps or fabricate timing.
"""
import time
import unicodedata
from .transcription import Transcript
from .transcript_reader import load_for_processing
from .long_transcription import merged_run
from .segmented_audio import MergedAudio

MAX_FLAGS=100
SHORT_WORD_MS=40
LONG_WORD_MS=2000
GAP_MS=5000
LOW_LANGUAGE_CONFIDENCE=0.6


def normalize_text(text):
    """NFC plus whitespace normalization for comparison/display only.

    Preserve punctuation, case, joiners, accents and all lexical content.
    Reject non-whitespace control characters and invalid Unicode rather than
    silently removing potentially meaningful content.
    """
    if not isinstance(text,str) or len(text)>20000:
        raise ValueError("Invalid normalization input")
    if any(unicodedata.category(c)=="Cs" or
           (unicodedata.category(c)=="Cc" and not c.isspace()) for c in text):
        raise ValueError("Invalid control character")
    return " ".join(unicodedata.normalize("NFC",text).split())


def diagnose(transcript):
    if not isinstance(transcript,(Transcript,MergedAudio)):
        raise ValueError("Expected validated transcript representation")
    flags=[]
    totals=dict.fromkeys(("short_word","long_word","long_gap","missing_word_timing",
                         "text_normalization_needed","invalid_text","low_language_confidence",
                         "no_segments","merge_conflict"),0)

    def flag(code,start=None,end=None):
        totals[code]+=1
        if len(flags)<MAX_FLAGS:
            flags.append({"code":code,"start_ms":start,"end_ms":end})

    previous=0
    speech_ms=word_ms=word_count=timed_segments=largest_gap=0
    for segment in transcript.segments:
        if segment.start_ms<previous or segment.end_ms>transcript.audio_ms:
            raise ValueError("Invalid segment coverage")
        gap=segment.start_ms-previous
        largest_gap=max(largest_gap,gap)
        if gap>=GAP_MS:
            flag("long_gap",previous,segment.start_ms)
        previous=segment.end_ms
        speech_ms+=segment.end_ms-segment.start_ms
        if segment.words:
            timed_segments+=1
        else:
            flag("missing_word_timing",segment.start_ms,segment.end_ms)
        try:
            if normalize_text(segment.text)!=segment.text:
                flag("text_normalization_needed",segment.start_ms,segment.end_ms)
        except ValueError:
            flag("invalid_text",segment.start_ms,segment.end_ms)
        for word in segment.words:
            duration=word.end_ms-word.start_ms
            word_count+=1
            word_ms+=duration
            if duration<SHORT_WORD_MS:
                flag("short_word",word.start_ms,word.end_ms)
            elif duration>LONG_WORD_MS:
                flag("long_word",word.start_ms,word.end_ms)
    trailing=transcript.audio_ms-previous
    largest_gap=max(largest_gap,trailing)
    if trailing>=GAP_MS:
        flag("long_gap",previous,transcript.audio_ms)
    if not transcript.segments:
        flag("no_segments")
    confidence=getattr(transcript,"language_confidence",None)
    if confidence is not None and confidence<LOW_LANGUAGE_CONFIDENCE:
        flag("low_language_confidence")
    conflicts=getattr(transcript,"overlapping_segments_discarded",0)
    if conflicts:
        flag("merge_conflict")
    return {"audio_ms":transcript.audio_ms,"segment_coverage_ms":speech_ms,
            "segment_coverage_ratio":round(speech_ms/transcript.audio_ms,6),
            "word_coverage_ms":word_ms,"largest_untranscribed_gap_ms":largest_gap,
            "segments":len(transcript.segments),"segments_with_word_timing":timed_segments,
            "words":word_count,"language":transcript.language,
            "language_confidence":confidence,"merge_conflicts":conflicts,
            "context_segments_discarded":getattr(transcript,"context_segments_discarded",0),
            "review_counts":totals,"review_indicators":flags,
            "omitted_indicators":sum(totals.values())-len(flags),
            "accuracy_verified":False,"publishing_enabled":False}


def transcript_quality(conn,campaign_id,transcript_id,*,clock=time.time):
    stored=load_for_processing(conn,campaign_id,transcript_id,clock=clock)
    return {"id":transcript_id,"simulated":False,**diagnose(stored.transcript)}


def long_quality(conn,campaign_id,run_id,*,clock=time.time):
    result=merged_run(conn,campaign_id,run_id,clock=clock)
    return {"id":run_id,"simulated":result["simulated"],**diagnose(result["merged"])}
