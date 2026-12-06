"""Explicit read-only caption text pages for saved advisory drafts.

No historical text exposure, persistence, production editing or export.
"""
import json
import time

from .advisory_caption_text import preview,MAX_CUES
from .advisory_edit_recipe import _hex
from .advisory_edit_drafts import _selection,_reconstruct_saved_locked,_read
from .long_transcription import _eligible

PAGE_SIZE=8
MAX_PAGE=(MAX_CUES-1)//PAGE_SIZE
MAX_RESPONSE_BYTES=65536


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


def read_page(conn,campaign_id,lineage_sha256,draft_sha256,*,page=0,
              expected_base_sha256=None,clock=time.time):
    """Explicit fresh text read; later pages require exact base identity."""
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
            expected_base_sha256=expected_base_sha256)
        response=_page(result,campaign_id,lineage_sha256,compatibility["compatibility_sha256"],page)
        _eligible(conn,run,clock)
    _eligible(conn,run,clock)
    return response


def page_report(data_dir,campaign_id,lineage_sha256,draft_sha256,**options):
    return _read(data_dir,read_page,campaign_id,lineage_sha256,draft_sha256,**options)
