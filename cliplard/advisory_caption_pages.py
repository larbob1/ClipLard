"""Explicit read-only caption text pages for saved advisory drafts.

No historical text exposure, persistence, production editing or export.
"""
import json
import time

from .advisory_caption_text import preview,MAX_CUES
from .advisory_edit_recipe import _hex
from .advisory_edit_drafts import _selection,_reconstruct_saved_locked,_read
from .long_transcription import _eligible
from .desktop_validation import parse_request

PAGE_SIZE=8
MAX_PAGE=(MAX_CUES-1)//PAGE_SIZE
MAX_RESPONSE_BYTES=65536
MAX_INPUT=16384


def _page(report,campaign_id,lineage_sha256,compatibility_sha256,page):
    """Bound the actual ASCII JSON wire representation, including newline."""
    total=len(report["cues"])
    page=min(page,max(0,(total-1)//PAGE_SIZE))
    result={**{k:v for k,v in report.items() if k!="cues"},
        "campaign_id":campaign_id,"lineage_sha256":lineage_sha256,
        "compatibility_sha256":compatibility_sha256,"page":page,
        "page_size":PAGE_SIZE,"total":total,
        "cues":report["cues"][page*PAGE_SIZE:(page+1)*PAGE_SIZE],
        "current_eligibility_checked":True}
    if len((json.dumps(result)+"\n").encode("utf-8"))>MAX_RESPONSE_BYTES:
        raise ValueError("Advisory caption page exceeds transport bound")
    return result


def _preview_page(conn,campaign_id,lineage_sha256,draft_sha256,*,page,
                  expected_base_sha256,replacements,clock):
    """Reconstruct exact original cues for both read and correction routes."""
    _selection(conn,campaign_id,lineage_sha256,draft_sha256)
    if (not _hex(draft_sha256,64) or type(page) is not int or not 0<=page<=MAX_PAGE
            or (expected_base_sha256 is not None and not _hex(expected_base_sha256,64))
            or (page!=0 and expected_base_sha256 is None)):
        raise ValueError("Invalid advisory caption page selection")
    with conn:
        conn.execute("BEGIN")
        run,_,item,compatibility,cues=_reconstruct_saved_locked(
            conn,campaign_id,lineage_sha256,draft_sha256,clock=clock)
        result=preview(item["recipe"],draft_sha256,compatibility,cues,
            expected_base_sha256=expected_base_sha256,replacements=replacements)
        response=_page(result,campaign_id,lineage_sha256,compatibility["compatibility_sha256"],page)
        _eligible(conn,run,clock)
    _eligible(conn,run,clock)
    return response


def read_page(conn,campaign_id,lineage_sha256,draft_sha256,*,page=0,
              expected_base_sha256=None,clock=time.time):
    """Explicit fresh text read; later pages require exact base identity."""
    return _preview_page(conn,campaign_id,lineage_sha256,draft_sha256,page=page,
        expected_base_sha256=expected_base_sha256,replacements=None,clock=clock)


def page_report(data_dir,campaign_id,lineage_sha256,draft_sha256,**options):
    return _read(data_dir,read_page,campaign_id,lineage_sha256,draft_sha256,**options)


def parse_correction_request(raw):
    """Bound and validate the exact JSON envelope before opening a database."""
    data=parse_request(raw,MAX_INPUT)
    if (type(data) is not dict or set(data)!={"page","expected_base_sha256","replacements"}
            or type(data["page"]) is not int or not 0<=data["page"]<=MAX_PAGE
            or not _hex(data["expected_base_sha256"],64)
            or type(data["replacements"]) is not list or len(data["replacements"])>MAX_CUES):
        raise ValueError("Invalid advisory caption correction request")
    previous=-1
    for item in data["replacements"]:
        if (type(item) is not dict or set(item)!={"index","expected_cue_sha256","text"}
                or type(item["index"]) is not int or not previous<item["index"]<MAX_CUES
                or not _hex(item["expected_cue_sha256"],64) or type(item["text"]) is not str):
            raise ValueError("Invalid advisory caption replacement")
        previous=item["index"]
    return data


def correction_report(data_dir,campaign_id,lineage_sha256,draft_sha256,raw,*,clock=time.time):
    """Read-only correction preview. All replacements are supplied anew.

    No persisted edit session: callers resubmit the same complete bounded patch
    list and expected base to obtain another page of the same revision.
    """
    request=parse_correction_request(raw)
    return _read(data_dir,_preview_page,campaign_id,lineage_sha256,draft_sha256,clock=clock,**request)
