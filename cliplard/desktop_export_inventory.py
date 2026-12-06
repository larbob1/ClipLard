"""Bounded recorded export selection, not a media or eligibility check."""
import math

from . import publication_inspection
from .clip_library import valid_output_record
from .desktop_validation import parse_request
from .publication_drafts import _id
from .render_profiles import get_profile

PAGE_SIZE=25
MAX_EXPORTS=10000
MAX_INPUT=512

_SCOPE=""" FROM rendered_clips r JOIN clip_candidates c ON c.id=r.candidate_id
    JOIN transcripts t ON t.id=c.transcript_id
    WHERE t.campaign_id=? AND r.state='exported'"""


def _page(value):
    if type(value) is not int or not 0<=value<(MAX_EXPORTS+PAGE_SIZE-1)//PAGE_SIZE:
        raise ValueError("Invalid export inventory page")
    return value


def preview(conn,campaign_id,page):
    _id(campaign_id)
    _page(page)
    if conn.in_transaction:
        raise ValueError("Export inventory requires idle connection")
    with conn:
        conn.execute("BEGIN")
        if conn.execute("SELECT 1 FROM campaigns WHERE id=?",(campaign_id,)).fetchone() is None:
            raise ValueError("Unknown campaign")
        observed=conn.execute("SELECT COUNT(*) FROM (SELECT r.id"+_SCOPE+" LIMIT ?)",
                              (campaign_id,MAX_EXPORTS+1)).fetchone()[0]
        total=min(observed,MAX_EXPORTS)
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        limit=min(PAGE_SIZE,max(0,total-page*PAGE_SIZE))
        rows=conn.execute("""SELECT r.id,r.candidate_id,r.output_sha256,r.size_bytes,
            r.duration_seconds,r.width,r.height,r.profile,r.created_at"""+_SCOPE+
            " ORDER BY r.created_at DESC,r.id LIMIT ? OFFSET ?",
            (campaign_id,limit,page*PAGE_SIZE)).fetchall()
        items=[]
        for identifier,candidate,digest,size,seconds,width,height,profile,created in rows:
            _id(identifier);_id(candidate)
            layout=get_profile(profile)
            if (not valid_output_record(size,digest)
                    or type(seconds) not in (int,float) or not math.isfinite(seconds)
                    or not 1<=seconds<=120.25
                    or type(width) is not int or not 1<=width<=16384
                    or type(height) is not int or not 1<=height<=16384
                    or layout.dimensions is not None and layout.dimensions!=(width,height)
                    or type(created) is not int or not 0<=created<=4102444800):
                raise ValueError("Invalid recorded export selection")
            items.append({"id":identifier,"candidate_id":candidate,"output_sha256":digest,
                          "size_bytes":size,"duration_ms":int(round(seconds*1000)),
                          "width":width,"height":height,"profile":profile,"created_at":created})
        if len(items)!=limit or len({item["id"] for item in items})!=limit:
            raise ValueError("Inconsistent export inventory page")
        return {"schema_version":1,"campaign_id":campaign_id,"page":page,"page_size":PAGE_SIZE,
                "total":total,"capacity":MAX_EXPORTS,"truncated":observed>MAX_EXPORTS,
                "items":items,"read_only":True,"recorded_only":True,"media_integrity_checked":False,
                "local_eligibility_checked":False,"publication_permission_verified":False,
                "publishing_enabled":False}


def report(data_dir,raw):
    request=parse_request(raw,MAX_INPUT)
    if not isinstance(request,dict) or set(request)!={"campaign_id","page"}:
        raise ValueError("Invalid export inventory request")
    _id(request["campaign_id"])
    _page(request["page"])
    with publication_inspection.database(data_dir) as conn:
        return preview(conn,request["campaign_id"],request["page"])
