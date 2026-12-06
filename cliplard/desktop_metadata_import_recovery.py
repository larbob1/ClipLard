"""Read-only observations of exact metadata identities, never an import receipt."""
import json
import time

from . import publication_inspection,publication_drafts as drafts
from .campaigns import get_campaign
from .desktop_validation import parse_request,safe_text
from .desktop_metadata_import import _entry
from .metadata import VideoMetadata
from .provider_contracts import PROVIDERS
from .scheduler_config import _epoch

MAX_INPUT=16384
MAX_ITEMS=10
MAX_RESPONSE=60000
_FIELDS={"campaign_id","provider","plan_sha256","file_sha256","items"}
_ITEM_FIELDS={"source_id","entry_sha256","prior_sha256","prior_last_seen","already_linked"}


def _hex(value):
    return isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value)


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if (not isinstance(r,dict) or set(r)!=_FIELDS or r["provider"] not in PROVIDERS
            or not _hex(r["plan_sha256"]) or not _hex(r["file_sha256"])
            or not isinstance(r["items"],list) or not 1<=len(r["items"])<=MAX_ITEMS):
        raise ValueError("Invalid metadata recovery reference")
    drafts._id(r["campaign_id"])
    seen=set()
    for row in r["items"]:
        if (not isinstance(row,dict) or set(row)!=_ITEM_FIELDS
                or not safe_text(row["source_id"],256) or not row["source_id"].strip()
                or row["source_id"] in seen or not _hex(row["entry_sha256"])
                or type(row["already_linked"]) is not bool
                or (r["provider"]=="rss" and not _hex(row["source_id"]))):
            raise ValueError("Invalid metadata recovery identity")
        if row["prior_sha256"] is None:
            if row["prior_last_seen"] is not None or row["already_linked"]:
                raise ValueError("Invalid absent prior reference")
        elif not _hex(row["prior_sha256"]) or type(row["prior_last_seen"]) is not int or not 0<=row["prior_last_seen"]<=4102444800:
            raise ValueError("Invalid prior metadata reference")
        seen.add(row["source_id"])
    return r


def _observe(conn,r,expected):
    identity=(r["provider"],expected["source_id"])
    linked=conn.execute("""SELECT 1 FROM campaign_external_candidates
        WHERE campaign_id=? AND provider=? AND source_id=?""",(r["campaign_id"],*identity)).fetchone() is not None
    # Bound text retrieval even if the stored row was created by a legacy importer.
    stored=conn.execute("""SELECT
        CASE WHEN typeof(creator_id)='text' AND length(CAST(creator_id AS BLOB))<=1024 THEN creator_id END,
        CASE WHEN typeof(title)='text' AND length(CAST(title AS BLOB))<=2000 THEN title END,
        CASE WHEN typeof(description)='text' AND length(CAST(description AS BLOB))<=80000 THEN description END,
        duration_seconds,first_seen,last_seen FROM external_metadata WHERE provider=? AND source_id=?""",identity).fetchone()
    record=None
    state="absent"
    if stored is None:
        if linked:
            raise ValueError("Inconsistent recorded metadata association")
    else:
        creator,title,description,duration,first,last=stored
        if type(first) is not int or type(last) is not int or not 0<=first<=last<=4102444800:
            raise ValueError("Invalid recorded metadata time")
        entry=VideoMetadata(*identity,creator,title,description,duration)
        entry_sha=drafts._digest(drafts._json(_entry(entry)))
        stored_sha=drafts._digest(drafts._json(list(stored)))
        record={"entry_sha256":entry_sha,"stored_sha256":stored_sha,"first_seen":first,
                "last_seen":last,"linked":linked}
        prior=expected["prior_last_seen"]
        if (linked and entry_sha==expected["entry_sha256"] and (prior is None or last>prior)):
            state="matching"
        elif (stored_sha==expected["prior_sha256"] and last==prior and linked==expected["already_linked"]):
            state="unchanged"
        else:
            state="conflicting"
    return {"source_id":expected["source_id"],"state":state,"record":record}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            # Paused campaigns may still inspect historical metadata.
            get_campaign(conn,r["campaign_id"])
            items=[_observe(conn,r,row) for row in r["items"]]
            counts={state:sum(row["state"]==state for row in items)
                    for state in ("matching","unchanged","conflicting","absent")}
            result={"schema_version":1,"reference":r,"observed_at":now,"items":items,"counts":counts,
                    "read_only":True,"recorded_only":True,"shared_metadata":True,
                    "import_attempt_verified":False,"absence_proves_failure":False,
                    "file_checked":False,"metadata_written":False,"media_acquired":False,
                    "network_contacted":False,"permission_granted":False,"publishing_enabled":False}
            if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
                raise ValueError("Metadata recovery response too large")
            return result
